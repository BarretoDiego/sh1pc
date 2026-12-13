/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "game.h"
#include "inline_no_dmpsx.h"
#include "bodyprog/bodyprog.h"
#include "bodyprog/gfx/world.h"
#include "bodyprog/map/terrain.h"
#include "bodyprog/formats/ipd.h"
#include "cgltf.h"
#include <SDL.h>
#include "PsyX/PsyX_render.h"
#include "psx/gtereg.h"
#include "psx/libgpu.h"
#include "psyq/libgs.h"
#include "hires_override.h"
#include "pc_bc_encode.h"
#include "pc_config.h"
#include "pc_modern_mesh.h"
#include "pc_modern_vertex.h"
#include "pc_skin_chara.h"
#include "pc_world_mesh.h"
#include "sh_log.h"

extern FILE* Pc_LooseFOpen(const char* path, const char* mode);
extern float PGXP_GetSzMax(void);
extern int   g_PsxUsePgxp;
extern int   g_currentOTBucketCount;
extern float g_PgxpNearZ;
extern s_MapTerrain g_Map;

extern s_WorldEnvWork g_WorldEnvWork;
extern PACKET* Pc_PacketBuf_End(void);
extern void func_80057228(MATRIX*, s32, SVECTOR*, VECTOR3*);
extern void GR_SetPbrTextures(unsigned int nrm, unsigned int orm);

#define WM_MAX_CHUNKS     2048
#define WM_MAX_UNITS      20000
#define WM_MAX_VERTS      1000000
#define WM_MAX_FILE_BYTES (256u * 1024u * 1024u)
#define WM_NEAR_Z         g_PgxpNearZ
#define WM_FAR_Z          65535.0f
#define WM_MAX_DRAWS      4096
#define WM_MAX_SPRITES    4096
#define WM_SLABS          24
/* An average town cell holds ~58 MB of textures, so a cell the game has not
 * asked for in this many frames is freed and decoded again on its return. */
#define WM_EVICT_FRAMES   600
/* Over the byte or cell budget, a cell the game skipped this long is freed
 * early: shorter would reload cells that merely left the view for a turn. */
#define WM_BUDGET_IDLE_FRAMES 120

enum { WM_IDLE, WM_ABSENT, WM_DECODED, WM_READY, WM_REJECTED };

typedef struct
{
    float p[3], normal[3], uv[2];
} WmVertex;

typedef struct
{
    int vertCount, triCount, material;
    WmVertex* verts;
    u32* tri;
} WmUnit;

enum { WM_BASE, WM_NORMAL, WM_ORM, WM_MAPS };

/* rgba holds BCn blocks once the worker has compressed it (bc = 1 or 3). */
typedef struct
{
    unsigned char* rgba;
    int w, h, bc, levels;
    size_t bytes;
    u32 texture;
    Uint64 hash;
} WmImage;

/* Neighbouring cells embed the same atlases: one GL texture per distinct
 * image keeps the resident set about a third smaller. */
typedef struct
{
    Uint64 hash;
    u32 texture;
    int refs;
    size_t bytes;
} WmTexture;

typedef struct
{
    WmImage map[WM_MAPS];
    int used;
    float tint[3];
} WmMat;

typedef struct
{
    char name[12];
    int item, state, unitCount, matCount, nextMat, logged, pending;
    int vertices, triangles;
    unsigned lastUse;
    float min[3], max[3];
    unsigned char sprites[WM_MAX_SPRITES];
    WmUnit* units;
    WmMat* mats;
} WmChunk;

typedef struct
{
    GrModernVertex* v;
    u32* idx;
    int vCount, iCount, vCap, iCap, shift, bucket, noCast;
    u32 texture, normal, orm;
} WmDraw;

static WmDraw s_draws[2][WM_MAX_DRAWS];
static int s_drawCount[2];
static WmChunk s_chunks[WM_MAX_CHUNKS];
/* Chunk indices in decode order: the worker owns a chunk from its push until
 * the main thread has uploaded it (pending). */
static int s_queue[WM_MAX_CHUNKS];
static int s_chunkCount, s_queued, s_uploaded;
static unsigned s_frame;
static WmTexture s_textures[8192];
static int s_textureCount;
static size_t s_textureBytes;
/* Read by the worker; set on the GL thread before the worker starts. */
static int s_compress;
static SDL_Thread* s_worker;
static SDL_sem* s_work;
static SDL_atomic_t s_stop, s_decoded;
static unsigned s_emits, s_batches, s_tris, s_clipped;
static Uint64 s_ticks, s_prepTicks;
static unsigned s_prepVerts;

static cgltf_result Wm_FileRead(const struct cgltf_memory_options* mem, const struct cgltf_file_options* file,
                                const char* path, cgltf_size* size, void** data)
{
    FILE* f = Pc_LooseFOpen(path, "rb");
    long n;
    void* bytes;

    (void)mem;
    (void)file;
    if (f == NULL)
        return cgltf_result_file_not_found;
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (n <= 0 || (unsigned long)n > WM_MAX_FILE_BYTES)
    {
        fclose(f);
        return cgltf_result_data_too_short;
    }
    bytes = malloc((size_t)n);
    if (bytes == NULL || fread(bytes, 1, (size_t)n, f) != (size_t)n)
    {
        free(bytes);
        fclose(f);
        return cgltf_result_io_error;
    }
    fclose(f);
    *size = (cgltf_size)n;
    *data = bytes;
    return cgltf_result_success;
}

static void Wm_FileRelease(const struct cgltf_memory_options* mem, const struct cgltf_file_options* file,
                           void* data, cgltf_size size)
{
    (void)mem;
    (void)file;
    (void)size;
    free(data);
}

static void Wm_ReleaseTexture(u32 texture)
{
    int i;
    for (i = 0; i < s_textureCount; i++)
        if (s_textures[i].texture == texture)
        {
            if (--s_textures[i].refs > 0)
                return;
            s_textureBytes -= s_textures[i].bytes;
            s_textures[i] = s_textures[--s_textureCount];
            break;
        }
    HiresOverride_DeleteTexture(texture);
}

static u32 Wm_AcquireTexture(const WmImage* im)
{
    static const u8 white[4] = {255,255,255,255};
    u32 texture;
    int i;
    for (i = 0; im->rgba && i < s_textureCount; i++)
        if (s_textures[i].hash == im->hash)
        {
            s_textures[i].refs++;
            return s_textures[i].texture;
        }
    texture = im->bc     ? Pc_BcCreateTexture(im->rgba, im->w, im->h, im->bc == 3, im->levels) :
              im->rgba   ? HiresOverride_CreateTextureRGBA(im->rgba, im->w, im->h) :
                           HiresOverride_CreateTextureRGBA(white, 1, 1);
    if (texture && im->rgba && s_textureCount < (int)(sizeof(s_textures) / sizeof(s_textures[0])))
    {
        s_textures[s_textureCount].hash = im->hash;
        s_textures[s_textureCount].texture = texture;
        s_textures[s_textureCount].bytes = im->bytes;
        s_textures[s_textureCount++].refs = 1;
        s_textureBytes += im->bytes;
    }
    return texture;
}

static void Wm_FreeChunk(WmChunk* c)
{
    int i, k;
    for (i = 0; i < c->unitCount; i++)
    {
        free(c->units[i].verts);
        free(c->units[i].tri);
    }
    if (c->mats)
        for (i = 0; i <= c->matCount; i++)
            for (k = 0; k < WM_MAPS; k++)
            {
                free(c->mats[i].map[k].rgba);
                if (c->mats[i].map[k].texture)
                    Wm_ReleaseTexture(c->mats[i].map[k].texture);
            }
    free(c->units);
    free(c->mats);
    c->units = NULL;
    c->mats = NULL;
    c->unitCount = c->matCount = c->nextMat = c->logged = 0;
    c->vertices = c->triangles = 0;
    memset(c->sprites, 0, sizeof(c->sprites));
}

static int Wm_Reject(WmChunk* c, cgltf_data* data, const char* reason)
{
    SH_DBG("[WORLDMESH] reject %s: %s", c->name, reason);
    Wm_FreeChunk(c);
    c->state = WM_REJECTED;
    if (data != NULL)
        cgltf_free(data);
    return 0;
}

static const cgltf_accessor* Wm_Attr(const cgltf_primitive* prim, cgltf_attribute_type type)
{
    cgltf_size i;

    for (i = 0; i < prim->attributes_count; i++)
        if (prim->attributes[i].type == type && prim->attributes[i].index == 0)
            return prim->attributes[i].data;
    return NULL;
}

static int Wm_DecodeImage(WmImage* out, const cgltf_texture_view* view)
{
    const cgltf_image* img = view->texture ? view->texture->image : NULL;
    const unsigned char* bytes;
    cgltf_size size, i;
    if (!view->texture)
        return 1;
    if (img == NULL || img->buffer_view == NULL || img->buffer_view->buffer->data == NULL)
        return 0;
    size = img->buffer_view->size;
    bytes = (const unsigned char*)img->buffer_view->buffer->data + img->buffer_view->offset;
    out->hash = 14695981039346656037ull ^ size;
    for (i = 0; i < size; i++)
        out->hash = (out->hash ^ bytes[i]) * 1099511628211ull;
    if (size == 0 || size >= 0xffffffffu ||
        HiresOverride_DecodeToRGBA(bytes, (unsigned)size, &out->rgba, &out->w, &out->h) != 0)
    {
        out->rgba = NULL;
        return 0;
    }
    out->bytes = (size_t)out->w * (size_t)out->h * 16 / 3;
    return 1;
}

/* The format is part of the image's identity: the same PNG as BC1 and as
 * RGBA8 are two different textures. */
static void Wm_Compress(WmImage* im, int bc3)
{
    unsigned char* blocks;
    size_t bytes;
    int levels;
    if (!s_compress || !im->rgba)
        return;
    blocks = Pc_BcEncodeMips(im->rgba, im->w, im->h, bc3, &levels, &bytes);
    if (!blocks)
        return;
    free(im->rgba);
    im->rgba = blocks;
    im->bc = bc3 ? 3 : 1;
    im->levels = levels;
    im->bytes = bytes;
    im->hash = (im->hash ^ (Uint64)im->bc) * 1099511628211ull;
}

static int Wm_DecodeMaterial(WmMat* mat, const cgltf_material* m)
{
    const cgltf_texture* mr;
    mat->tint[0] = mat->tint[1] = mat->tint[2] = 1.0f;
    if (m == NULL || !m->has_pbr_metallic_roughness)
        return 1;
    memcpy(mat->tint, m->pbr_metallic_roughness.base_color_factor, sizeof(mat->tint));
    if (!Wm_DecodeImage(&mat->map[WM_BASE], &m->pbr_metallic_roughness.base_color_texture) ||
        !Wm_DecodeImage(&mat->map[WM_NORMAL], &m->normal_texture))
        return 0;
    /* The shader reads one ORM map, glTF's packing: occlusion R, roughness G,
     * metal B. Separate occlusion and roughness images do not fit it. */
    mr = m->pbr_metallic_roughness.metallic_roughness_texture.texture;
    if (m->occlusion_texture.texture && mr && m->occlusion_texture.texture->image == mr->image &&
        !Wm_DecodeImage(&mat->map[WM_ORM], &m->occlusion_texture))
        return 0;
    if (mat->map[WM_BASE].rgba && m->alpha_mode == cgltf_alpha_mode_opaque)
    {
        size_t i, n = (size_t)mat->map[WM_BASE].w * (size_t)mat->map[WM_BASE].h;
        for (i = 0; i < n; i++)
            mat->map[WM_BASE].rgba[i * 4 + 3] = 255;
        /* Not the texels a MASK material sharing the image would upload. */
        mat->map[WM_BASE].hash = ~mat->map[WM_BASE].hash;
    }
    /* Normal maps stay RGBA8: BC1 bends them by ~5 degrees on average, which
     * the flashlight shows as blotches. */
    Wm_Compress(&mat->map[WM_BASE], m->alpha_mode != cgltf_alpha_mode_opaque);
    Wm_Compress(&mat->map[WM_ORM], 0);
    return 1;
}

static int Wm_AddUnit(WmChunk* c, const cgltf_data* data, const cgltf_primitive* prim, const float w[16])
{
    const cgltf_accessor* pos = Wm_Attr(prim, cgltf_attribute_type_position);
    const cgltf_accessor* uv = Wm_Attr(prim, cgltf_attribute_type_texcoord);
    const cgltf_accessor* normal = Wm_Attr(prim, cgltf_attribute_type_normal);
    cgltf_size count;
    WmUnit* u;
    int i, j;
    float co[3][3], det;

    if (prim->type != cgltf_primitive_type_triangles || !pos || !pos->count ||
        pos->count > WM_MAX_VERTS - c->vertices || c->unitCount >= WM_MAX_UNITS ||
        pos->type != cgltf_type_vec3 || pos->is_sparse ||
        (normal && (normal->type != cgltf_type_vec3 || normal->is_sparse)) ||
        (uv && (uv->type != cgltf_type_vec2 || uv->is_sparse)) ||
        (prim->indices && prim->indices->is_sparse))
        return 0;
    /* PSX semi-transparent faces (the flat shadows under parked cars) blend
     * with what lies under them; drawn opaque they become pale patches, and
     * left out the chunk merely lacks them. */
    if (prim->material && prim->material->alpha_mode == cgltf_alpha_mode_blend)
        return 1;
    count = prim->indices ? prim->indices->count : pos->count;
    if (!count || count % 3 || count / 3 > WM_MAX_VERTS - c->triangles ||
        pos->count + 2 * (count / 3) >= MAX_VERTEX_BUFFER_SIZE)
        return 0;
    if (c->unitCount % 64 == 0)
    {
        WmUnit* units = realloc(c->units, (c->unitCount + 64) * sizeof(*units));
        if (!units)
            return 0;
        c->units = units;
    }
    u = &c->units[c->unitCount++];
    u->vertCount = (int)pos->count;
    u->triCount = (int)count / 3;
    c->vertices += u->vertCount;
    c->triangles += u->triCount;
    u->material = prim->material ? (int)(prim->material - data->materials) : c->matCount;
    c->mats[u->material].used = 1;
    u->verts = calloc(pos->count, sizeof(*u->verts));
    u->tri = malloc(count * sizeof(*u->tri));
    if (!u->verts || !u->tri)
        return 0;

    /* Non-uniform node scales need the inverse transpose for normals. */
    for (i = 0; i < 3; i++)
        for (j = 0; j < 3; j++)
        {
            int a = (i + 1) % 3, b = (i + 2) % 3, x = (j + 1) % 3 * 4, y = (j + 2) % 3 * 4;
            co[i][j] = w[x+a] * w[y+b] - w[x+b] * w[y+a];
        }
    det = w[0]*co[0][0] + w[1]*co[1][0] + w[2]*co[2][0];
    for (i = 0; i < u->vertCount; i++)
    {
        WmVertex* v = &u->verts[i];
        float p[3], n[3] = {0, 0, 0};
        if (!cgltf_accessor_read_float(pos, i, p, 3) ||
            (normal && !cgltf_accessor_read_float(normal, i, n, 3)) ||
            (uv && !cgltf_accessor_read_float(uv, i, v->uv, 2)))
            return 0;
        for (j = 0; j < 3; j++)
        {
            float sign = j == 0 ? 1.f : -1.f;
            v->p[j] = sign * 256.f * (w[j]*p[0] + w[4+j]*p[1] + w[8+j]*p[2] + w[12+j]);
            v->normal[j] = sign * (det < 0 ? -1.f : 1.f) * (co[j][0]*n[0] + co[j][1]*n[1] + co[j][2]*n[2]);
            if (!isfinite(v->p[j]) || fabsf(v->p[j]) > 1.e8f || !isfinite(v->normal[j]))
                return 0;
            c->min[j] = fminf(c->min[j], v->p[j]);
            c->max[j] = fmaxf(c->max[j], v->p[j]);
        }
    }
    for (i = 0; i < (int)count; i++)
    {
        cgltf_size k = prim->indices ? cgltf_accessor_read_index(prim->indices, i) : (cgltf_size)i;
        if (k >= pos->count)
            return 0;
        u->tri[i] = (u32)k;
    }
    if (!normal)
        for (i = 0; i < (int)count; i += 3)
        {
            float* a = u->verts[u->tri[i]].p;
            float* b = u->verts[u->tri[i+1]].p;
            float* d = u->verts[u->tri[i+2]].p;
            for (j = 0; j < 3; j++)
            {
                int x = (j+1)%3, y = (j+2)%3, k;
                float n = (b[x]-a[x])*(d[y]-a[y]) - (b[y]-a[y])*(d[x]-a[x]);
                for (k = 0; k < 3; k++)
                    u->verts[u->tri[i+k]].normal[j] += n;
            }
        }
    for (i = 0; i < u->vertCount; i++)
    {
        float* n = u->verts[i].normal;
        float len = sqrtf(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);
        if (len > 0.f)
            for (j = 0; j < 3; j++)
                n[j] /= len;
    }
    return 1;
}

static int Wm_CompareMaterial(const void* a, const void* b)
{
    return ((const WmUnit*)a)->material - ((const WmUnit*)b)->material;
}

static int Wm_Load(WmChunk* c)
{
    char path[64];
    cgltf_options opt = {0};
    cgltf_data* data = NULL;
    cgltf_result res;
    int mi;
    cgltf_size ni, pi;
    unsigned t0 = SDL_GetTicks();

    snprintf(path, sizeof(path), "gamedata/load/%s/%.11s.glb", c->item ? "ITEM" : "BG", c->name);
    opt.file.read = Wm_FileRead;
    opt.file.release = Wm_FileRelease;
    opt.type = cgltf_file_type_glb;
    res = cgltf_parse_file(&opt, path, &data);
    if (res == cgltf_result_file_not_found)
    {
        c->state = WM_ABSENT;
        return 0;
    }
    if (res != cgltf_result_success)
        return Wm_Reject(c, NULL, "not a readable GLB");
    if (data->buffers_count != 1 || data->buffers[0].uri || !data->bin ||
        data->materials_count > 1024 || cgltf_load_buffers(&opt, data, NULL) != cgltf_result_success ||
        cgltf_validate(data) != cgltf_result_success)
        return Wm_Reject(c, data, "invalid or external GLB data");

    c->matCount = (int)data->materials_count;
    c->mats = calloc(c->matCount + 1, sizeof(WmMat));
    if (!c->mats)
        return Wm_Reject(c, data, "out of memory");
    for (mi = 0; mi < 3; mi++)
    {
        c->min[mi] = 1.e30f;
        c->max[mi] = -1.e30f;
    }
    for (ni = 0; ni < data->nodes_count; ni++)
    {
        const cgltf_node* node = &data->nodes[ni];
        const cgltf_node* parent;
        float world[16];
        int depth = 0;
        if (!node->mesh || (node->mesh->name && !strncmp(node->mesh->name, "COL_", 4)))
            continue;
        for (parent = node; parent; parent = parent->parent)
        {
            int type, id;
            if (++depth > 64)
                return Wm_Reject(c, data, "node depth");
            if (parent->name && !strncmp(parent->name, "COL_", 4))
                break;
            if (parent->name && sscanf(parent->name, "BILLBOARD_t%1d__i%5d", &type, &id) == 2 &&
                id >= 0 && id < WM_MAX_SPRITES && type >= 0 && type <= 1)
                c->sprites[id] = type + 1;
        }
        if (parent)
            continue;
        cgltf_node_transform_world(node, world);
        for (pi = 0; pi < node->mesh->primitives_count; pi++)
            if (!Wm_AddUnit(c, data, &node->mesh->primitives[pi], world))
                return Wm_Reject(c, data, "unsupported or oversized primitive");
    }
    if (!c->unitCount)
        return Wm_Reject(c, data, "no triangle geometry");
    for (mi = 0; mi <= c->matCount; mi++)
        if (c->mats[mi].used && !Wm_DecodeMaterial(&c->mats[mi], mi < c->matCount ? data->materials+mi : NULL))
            return Wm_Reject(c, data, "embedded texture failed");
    cgltf_free(data);
    qsort(c->units, c->unitCount, sizeof(WmUnit), Wm_CompareMaterial);
    c->state = WM_DECODED;
    SH_DBG("[WORLDMESH] decoded %s: %d units, %d tris, %d verts, %d materials, %u ms (worker)",
           c->name, c->unitCount, c->triangles, c->vertices, c->matCount, SDL_GetTicks() - t0);
    return 1;
}

static int SDLCALL Wm_Worker(void* unused)
{
    int next = 0;
    (void)unused;
    while (SDL_SemWait(s_work) == 0 && !SDL_AtomicGet(&s_stop))
    {
        Wm_Load(&s_chunks[s_queue[next % WM_MAX_CHUNKS]]);
        SDL_MemoryBarrierRelease();
        SDL_AtomicSet(&s_decoded, ++next);
    }
    return 0;
}

static void Wm_Stop(void)
{
    SDL_AtomicSet(&s_stop, 1);
    SDL_SemPost(s_work);
    SDL_WaitThread(s_worker, NULL);
    SDL_DestroySemaphore(s_work);
}

static WmChunk* Wm_Find(const char* name, int item)
{
    int i;
    WmChunk* c;
    for (i = 0; i < s_chunkCount; i++)
    {
        c = &s_chunks[i];
        if (c->item != item || strcmp(name, c->name))
            continue;
        if (c->pending)
            return NULL;
        c->lastUse = s_frame;
        if (c->state == WM_READY)
            return c;
        if (c->state != WM_IDLE)
            return NULL;
        break;
    }
    if (i == s_chunkCount && s_chunkCount >= WM_MAX_CHUNKS)
        return NULL;
    if (!s_worker)
    {
        s_compress = g_PcConfig.worldTexCompress && Pc_BcSupported();
        s_work = SDL_CreateSemaphore(0);
        if (!s_work)
            return NULL;
        s_worker = SDL_CreateThread(Wm_Worker, "world-glb", NULL);
        if (!s_worker)
        {
            SDL_DestroySemaphore(s_work);
            return NULL;
        }
        atexit(Wm_Stop);
    }
    c = &s_chunks[i];
    c->item = item;
    c->lastUse = s_frame;
    snprintf(c->name, sizeof(c->name), "%s", name);
    s_queue[s_queued % WM_MAX_CHUNKS] = i;
    c->pending = 1;
    if (SDL_SemPost(s_work))
    {
        c->pending = 0;
        return NULL;
    }
    s_queued++;
    if (i == s_chunkCount)
        s_chunkCount++;
    return NULL;
}

static void Wm_EvictChunk(WmChunk* c, const char* why)
{
    SH_DBG("[WORLDMESH] evict %s%s: %s, unused for %u frames (%.0f MB textures)", c->item ? "ITEM/" : "",
           c->name, why, s_frame - c->lastUse, s_textureBytes / 1048576.0);
    Wm_FreeChunk(c);
    c->state = WM_IDLE;
}

static void Wm_Evict(void)
{
    const size_t budget = (size_t)g_PcConfig.worldMeshBudgetMb * 1048576u;
    const int maxChunks = g_PcConfig.worldMeshMaxChunks;
    int i, resident = 0;
    for (i = 0; i < s_chunkCount; i++)
    {
        WmChunk* c = &s_chunks[i];
        if (c->pending || c->state != WM_READY)
            continue;
        if (s_frame - c->lastUse > WM_EVICT_FRAMES)
            Wm_EvictChunk(c, "idle");
        else
            resident++;
    }
    while ((budget && s_textureBytes > budget) || (maxChunks && resident > maxChunks))
    {
        WmChunk* oldest = NULL;
        for (i = 0; i < s_chunkCount; i++)
        {
            WmChunk* c = &s_chunks[i];
            if (!c->pending && c->state == WM_READY && s_frame - c->lastUse > WM_BUDGET_IDLE_FRAMES &&
                (!oldest || c->lastUse < oldest->lastUse))
                oldest = c;
        }
        if (!oldest)
            break;
        Wm_EvictChunk(oldest, budget && s_textureBytes > budget ? "over texture budget" : "over cell limit");
        resident--;
    }
}

static void Wm_Shrink(void** p, int* cap, int used, size_t size)
{
    void* q;
    if (*cap <= 4 * used + 1024)
        return;
    if (!used)
    {
        free(*p);
        *p = NULL;
        *cap = 0;
        return;
    }
    q = realloc(*p, (size_t)(2 * used) * size);
    if (q)
    {
        *p = q;
        *cap = 2 * used;
    }
}

/* A draw slot takes whatever material and depth slab the frame hands it, so
 * kept at its high-water mark every slot drifted up to the largest batch it
 * ever held: 660 MB after four minutes in a street. Each is cut back to what
 * it held the last time this buffer was filled. */
static void Wm_TrimDraws(int buf)
{
    int i;
    for (i = 0; i < WM_MAX_DRAWS; i++)
    {
        WmDraw* d = &s_draws[buf][i];
        int live = i < s_drawCount[buf];
        Wm_Shrink((void**)&d->v, &d->vCap, live ? d->vCount : 0, sizeof(*d->v));
        Wm_Shrink((void**)&d->idx, &d->iCap, live ? d->iCount : 0, sizeof(*d->idx));
    }
}

void Pc_WorldMesh_BeginFrame(void)
{
    /* Uploads stop for the frame after ~3 ms: a 2048x2048 map with its mips
     * costs several, and a walk can bring in a dozen cells at once. */
    const Uint64 t0 = SDL_GetPerformanceCounter(), limit = SDL_GetPerformanceFrequency() * 3 / 1000;
    int decoded;
    Wm_TrimDraws(g_ActiveBufferIdx & 1);
    s_drawCount[g_ActiveBufferIdx & 1] = 0;
    if (!s_worker)
        return;
    s_frame++;
    Wm_Evict();
    decoded = SDL_AtomicGet(&s_decoded);
    SDL_MemoryBarrierAcquire();
    while (s_uploaded < decoded)
    {
        WmChunk* c = &s_chunks[s_queue[s_uploaded % WM_MAX_CHUNKS]];
        while (c->state == WM_DECODED && c->nextMat <= c->matCount)
        {
            WmMat* m = &c->mats[c->nextMat];
            int k;
            Uint64 m0 = SDL_GetPerformanceCounter();
            if (m->used && m0 - t0 > limit)
                return;
            for (k = 0; m->used && k < WM_MAPS; k++)
            {
                WmImage* im = &m->map[k];
                if (!im->rgba && k != WM_BASE)
                    continue;
                im->texture = Wm_AcquireTexture(im);
                if (!im->texture)
                {
                    Wm_Reject(c, NULL, "GPU texture upload");
                    break;
                }
                free(im->rgba);
                im->rgba = NULL;
            }
            if (SDL_GetPerformanceCounter() - m0 > limit * 5)
                SH_DBG("[WORLDMESH] slow upload %s material %d: %.1f ms", c->name, c->nextMat,
                       (SDL_GetPerformanceCounter() - m0) * 1000.0 / SDL_GetPerformanceFrequency());
            c->nextMat++;
        }
        if (c->state == WM_DECODED)
            c->state = WM_READY;
        c->pending = 0;
        s_uploaded++;
    }
}

static WmChunk* Wm_Map(const s_IpdHeader* hdr)
{
    char name[12];
    int n = g_Map.mapTagSize;
    if (!g_PcConfig.worldMesh || !g_PcConfig.allowLooseFiles || !hdr || n <= 0 || n > 4)
        return NULL;
    snprintf(name, sizeof(name), "%.*s%02X%02X", n, g_Map.mapTag, (unsigned)(u8)hdr->cellX, (unsigned)(u8)hdr->cellZ);
    return Wm_Find(name, 0);
}

int Pc_WorldMesh_ChunkActive(const s_IpdHeader* hdr)
{
    return Wm_Map(hdr) != NULL;
}

int Pc_WorldMesh_HasBillboard(const s_IpdHeader* hdr, int buffer, int slot)
{
    WmChunk* c = Wm_Map(hdr);
    int i, id = slot;
    for (i = 0; i < buffer; i++)
        id += hdr->modelBuffers[i].field_1;
    return c && id < WM_MAX_SPRITES && c->sprites[id] &&
           c->sprites[id] == hdr->modelBuffers[buffer].field_10[slot].pad + 1;
}

static float Wm_Shade(const float* p, const float* n)
{
    const s_WorldEnvWork* e = &g_WorldEnvWork;
    const SVECTOR* l = &e->field_74;
    float light = e->field_20;
    if (e->field_0 == 1)
    {
        float x = p[0]-e->field_7C.vx, y = p[1]-e->field_7C.vy, z = p[2]-e->field_7C.vz;
        float sz = fminf(65535.f, fmaxf(8.f, (x*x+y*y+z*z)/4096.f));
        float a = floorf(fminf(2047.f, fmaxf(0.f, (l->vx*x+l->vy*y+l->vz*z)/(256.f*sz))));
        float b = floorf(fminf(2047.f, fmaxf(0.f, (n[0]*x+n[1]*y+n[2]*z)*15.875f/sz)));
        float d = floorf(fminf(4096.f, fmaxf(0.f, e->field_4C*256.f/sz)));
        float shade = fmaxf(floorf((a*b+b*floorf(d/16.f))/32.f)-16.f, 0.f);
        shade += fminf(floorf(a*.5f)+floorf(d*.25f), 48.f);
        return fminf(shade+floorf(light/32.f), e->field_3)/128.f;
    }
    if (e->field_0)
        light += fmaxf(0.f, (l->vx*n[0]+l->vy*n[1]+l->vz*n[2])*(4064.f/4096.f));
    return fminf(255.f, fmaxf(0.f, floorf(light/32.f)))/128.f;
}

typedef struct
{
    float m[9], t[3], ox, oy, h, scale, offset[3], xl, yl;
    int depthKind;
} WmView;

static void Wm_Project(GrModernVertex* v, const WmView* view)
{
    float inv = view->h / v->vsz;
    v->x = v->ppx = view->ox + v->vsx*inv;
    v->y = v->ppy = view->oy + v->vsy*inv;
    v->ppw = v->vsz;
    v->fog = (char)Pc_SkinChara_FogAt((int)v->vsz);
    v->reserved = view->depthKind;
    v->ny = 1.f;
    v->a = 255;
}

static void Wm_Clip(WmDraw* d, const u32 tri[3], const WmView* view)
{
    u32 poly[4];
    int i, count = 0;
    for (i = 0; i < 3; i++)
    {
        const GrModernVertex* a = d->v + tri[(i+2)%3];
        const GrModernVertex* b = d->v + tri[i];
        if ((a->vsz < WM_NEAR_Z) != (b->vsz < WM_NEAR_Z))
        {
            float t = (WM_NEAR_Z-a->vsz)/(b->vsz-a->vsz);
            GrModernVertex* v = &d->v[d->vCount];
            *v = *a;
            v->vsx += t*(b->vsx-a->vsx);
            v->vsy += t*(b->vsy-a->vsy);
            v->vsz = WM_NEAR_Z;
            v->u += t*(b->u-a->u);
            v->v += t*(b->v-a->v);
            v->r = (u8)(a->r+t*(b->r-a->r));
            v->g = (u8)(a->g+t*(b->g-a->g));
            v->b = (u8)(a->b+t*(b->b-a->b));
            Wm_Project(v, view);
            poly[count++] = d->vCount++;
        }
        if (b->vsz >= WM_NEAR_Z)
            poly[count++] = tri[i];
    }
    for (i = 2; i < count; i++)
    {
        d->idx[d->iCount++] = poly[0];
        d->idx[d->iCount++] = poly[i-1];
        d->idx[d->iCount++] = poly[i];
    }
    s_clipped++;
}

static int Wm_Grow(void** p, int* cap, int need, size_t size, int step)
{
    void* q;
    int n;
    if (need <= *cap)
        return 1;
    n = (MAX(need, *cap + *cap / 2) + step - 1) / step * step;
    q = realloc(*p, (size_t)n * size);
    if (!q)
        return 0;
    *p = q;
    *cap = n;
    return 1;
}

static void Wm_Vertex(GrModernVertex* v, const WmVertex* src, const float* xyz, const WmMat* mat, const WmView* view)
{
    const CVECTOR* tint = &g_WorldEnvWork.worldTintColor;
    float p[3], shade;
    int j;
    for (j = 0; j < 3; j++)
        p[j] = src->p[j]*view->scale + view->offset[j];
    *v = (GrModernVertex){0};
    v->vsx = xyz[0];
    v->vsy = xyz[1];
    v->vsz = xyz[2];
    v->u = fminf(1.f, fmaxf(0.f, src->uv[0]))*256.f;
    v->v = fminf(1.f, fmaxf(0.f, src->uv[1]))*256.f;
    shade = Wm_Shade(p, src->normal);
    v->r = (u8)fminf(255.f, tint->r * mat->tint[0] * shade);
    v->g = (u8)fminf(255.f, tint->g * mat->tint[1] * shade);
    v->b = (u8)fminf(255.f, tint->b * mat->tint[2] * shade);
    if (v->vsz >= WM_NEAR_Z)
        Wm_Project(v, view);
}

/* One material's draws, a draw per depth slab. */
typedef struct
{
    WmDraw* draws;
    int end, shift, slab[WM_SLABS];
    const WmMat* mat;
} WmBatch;

/* Two slabs an octave of view depth. */
static int Wm_SlabOf(float z)
{
    int s = z > 128.f ? (int)(2.f*log2f(z/128.f)) : 0;
    return s < WM_SLABS ? s : WM_SLABS-1;
}

static WmDraw* Wm_SlabDraw(WmBatch* b, int s)
{
    WmDraw* d;
    if (b->slab[s] >= 0 && b->draws[b->slab[s]].vCount + 5 < MAX_VERTEX_BUFFER_SIZE)
        return b->draws + b->slab[s];
    if (b->end >= WM_MAX_DRAWS)
        return NULL;
    b->slab[s] = b->end++;
    d = b->draws + b->slab[s];
    d->vCount = d->iCount = d->bucket = 0;
    d->texture = b->mat->map[WM_BASE].texture;
    d->normal = b->mat->map[WM_NORMAL].texture;
    d->orm = b->mat->map[WM_ORM].texture;
    d->shift = b->shift;
    return d;
}

/* Only triangles that can reach the screen, and only the vertices they use,
 * are sent: a unit is often a whole chunk's worth of one material. */
static int Wm_Append(WmBatch* b, const WmUnit* u, const WmMat* mat, const WmView* view)
{
    static float* xyz;
    static u8* oc;
    static int *map, *mapDraw;
    static int cap[4];
    const float* m = view->m;
    unsigned common = 0xff;
    int i, j;
    if (!Wm_Grow((void**)&xyz, &cap[0], u->vertCount*3, sizeof(*xyz), 3*1024) ||
        !Wm_Grow((void**)&oc, &cap[1], u->vertCount, sizeof(*oc), 1024) ||
        !Wm_Grow((void**)&map, &cap[2], u->vertCount, sizeof(*map), 1024) ||
        !Wm_Grow((void**)&mapDraw, &cap[3], u->vertCount, sizeof(*mapDraw), 1024))
        return 0;
    for (i = 0; i < u->vertCount; i++)
    {
        const float* sp = u->verts[i].p;
        float p[3], x, y, z;
        for (j = 0; j < 3; j++)
            p[j] = sp[j]*view->scale + view->offset[j];
        x = m[0]*p[0] + m[1]*p[1] + m[2]*p[2] + view->t[0];
        y = m[3]*p[0] + m[4]*p[1] + m[5]*p[2] + view->t[1];
        z = m[6]*p[0] + m[7]*p[1] + m[8]*p[2] + view->t[2];
        xyz[i*3] = x;
        xyz[i*3+1] = y;
        xyz[i*3+2] = z;
        oc[i] = (x < -view->xl*z ? 1 : 0) | (x > view->xl*z ? 2 : 0) | (y < -view->yl*z ? 4 : 0) |
                (y > view->yl*z ? 8 : 0) | (z < WM_NEAR_Z ? 16 : 0) | (z > WM_FAR_Z ? 32 : 0);
        common &= oc[i];
        mapDraw[i] = -1;
    }
    if (common)
        return 1;
    for (i = 0; i < u->triCount; i++)
    {
        const u32* t = u->tri + 3*i;
        float avg;
        u32 tri[3];
        int inside = 0, di, bucket;
        WmDraw* d;
        if (oc[t[0]] & oc[t[1]] & oc[t[2]])
            continue;
        avg = (xyz[t[0]*3+2] + xyz[t[1]*3+2] + xyz[t[2]*3+2]) / 3.f;
        d = Wm_SlabDraw(b, Wm_SlabOf(avg));
        if (!d || !Wm_Grow((void**)&d->v, &d->vCap, d->vCount + 5, sizeof(*d->v), 256) ||
            !Wm_Grow((void**)&d->idx, &d->iCap, d->iCount + 6, sizeof(*d->idx), 512))
            return 0;
        di = (int)(d - b->draws);
        for (j = 0; j < 3; j++)
        {
            int k = (int)t[j];
            if (mapDraw[k] != di)
            {
                mapDraw[k] = di;
                map[k] = d->vCount;
                Wm_Vertex(d->v + d->vCount++, u->verts + k, xyz + k*3, mat, view);
            }
            tri[j] = (u32)map[k];
            inside += d->v[tri[j]].vsz >= WM_NEAR_Z;
        }
        if (inside == 3)
        {
            memcpy(d->idx+d->iCount, tri, sizeof(tri));
            d->iCount += 3;
        }
        else
            Wm_Clip(d, tri, view);
        bucket = 1 + ((int)fmaxf(avg, 0.f) >> (b->shift + 2));
        d->bucket = MAX(d->bucket, MIN(bucket, ORDERING_TABLE_SIZE-1));
    }
    return 1;
}

static int Wm_Emit(WmChunk* c, const MATRIX* vm, const MATRIX* wm, GsOT* ot, int shift,
                   const float center[3], float extent, int held)
{
    int buf = g_ActiveBufferIdx & 1;
    int start = s_drawCount[buf], end, i, j;
    WmView v = {0};
    WmBatch b;
    Uint64 t0 = SDL_GetPerformanceCounter();
    if (!c || !vm || !wm || !ot)
        return 0;
    v.scale = 1.f;
    if (center)
    {
        float span = 0.f;
        for (i = 0; i < 3; i++)
            span = fmaxf(span, c->max[i]-c->min[i]);
        if (span < .0001f || extent <= 0.f)
            return 0;
        v.scale = extent/span;
        for (i = 0; i < 3; i++)
            v.offset[i] = center[i] - .5f*(c->max[i]+c->min[i])*v.scale;
    }
    if (g_WorldEnvWork.field_0)
        func_80057228((MATRIX*)wm, g_WorldEnvWork.field_54, &g_WorldEnvWork.field_58, &g_WorldEnvWork.field_60);
    PsyX_GetDrawEnvOffset(&v.ox, &v.oy);
    v.ox += C2_OFX/65536.f;
    v.oy += C2_OFY/65536.f;
    v.h = C2_H;
    /* The view's own half-extent with room for the widest Hor+ aspect. */
    v.xl = 3.f*fmaxf(C2_OFX/65536.f, 160.f)/fmaxf(v.h, 1.f);
    v.yl = 2.f*fmaxf(C2_OFY/65536.f, 120.f)/fmaxf(v.h, 1.f);
    v.depthKind = held ? 3 : c->item ? 2 : 1;
    for (i = 0; i < 3; i++)
    {
        v.t[i] = vm->t[i];
        for (j = 0; j < 3; j++)
            v.m[i*3+j] = vm->m[i][j]/4096.f;
    }
    b.draws = s_draws[buf];
    b.end = start;
    b.shift = shift;
    /* Commit only complete models. The stock path must remain usable on allocation failure. */
    for (i = 0; i < c->unitCount;)
    {
        int material = c->units[i].material;
        b.mat = c->mats + material;
        for (j = 0; j < WM_SLABS; j++)
            b.slab[j] = -1;
        do
        {
            if (!Wm_Append(&b, c->units+i, c->mats+material, &v))
                return 0;
            i++;
        } while (i < c->unitCount && c->units[i].material == material);
    }
    end = b.end;
    if ((size_t)(Pc_PacketBuf_End()-GsOUT_PACKET_P) < (end-start)*sizeof(DR_PSYX_MODERN_MESH))
        return 0;
    /* Each slab sorts at the farthest of its triangles, as the stock world sorts
     * each face by its own depth: a decal, blob shadow or glow lying on the
     * surface (a bucket nearer than its host) and anything nearer than the slab
     * still paints after it. The slab's depth span bounds how far behind it a
     * later-painted prim can be. */
    for (i = start; i < end; i++)
    {
        extern int g_PsyX_NoShadowCast;
        DR_PSYX_MODERN_MESH* pkt = (DR_PSYX_MODERN_MESH*)GsOUT_PACKET_P;
        WmDraw* d = b.draws+i;
        /* Harry's held item keeps the stock path's no-cast: from the first-person
         * eye the flashlight would throw the gun's silhouette across the wall. */
        d->noCast = held && g_PsyX_NoShadowCast;
        if (!d->iCount)
            continue;
        setlen(pkt, 2);
        pkt->code[0] = 0xB3000000;
        pkt->code[1] = PC_WORLD_HANDLE_MASK | ((u32)buf << 16) | (u32)i;
        addPrim(&ot->org[MAX(d->bucket, 1)], pkt);
        GsOUT_PACKET_P += sizeof(*pkt);
        s_tris += d->iCount/3;
        s_batches++;
    }
    s_drawCount[buf] = end;
    if (!c->logged && end > start)
    {
        SH_DBG("[WORLDMESH] active %s/%s: %d units -> %d draws, light=%d, pgxp=%d, extent=%.1f, view %.0f,%.0f h=%.0f",
               c->item ? "ITEM" : "BG", c->name, c->unitCount, end-start, g_WorldEnvWork.field_0, g_PsxUsePgxp, extent,
               v.ox, v.oy, v.h);
        c->logged = 1;
    }
    s_ticks += SDL_GetPerformanceCounter()-t0;
    if (++s_emits == 600)
    {
        int i, resident = 0, refs = 0;
        for (i = 0; i < s_chunkCount; i++)
            resident += s_chunks[i].state == WM_READY && !s_chunks[i].pending;
        for (i = 0; i < s_textureCount; i++)
            refs += s_textures[i].refs;
        SH_DBG("[WORLDMESH] %u emits, %u draws, %u tris, %u near clips, %.3f ms CPU/emit, upload %.3f ms/draw for %u verts/draw;"
               " %d resident, %d textures (%.0f MB%s) for %d maps",
               s_emits, s_batches, s_tris, s_clipped, s_ticks*1000.0/SDL_GetPerformanceFrequency()/s_emits,
               s_batches ? s_prepTicks*1000.0/SDL_GetPerformanceFrequency()/s_batches : 0.0,
               s_batches ? s_prepVerts/s_batches : 0u, resident, s_textureCount, s_textureBytes / 1048576.0,
               s_compress ? ", BC1/BC3" : "", refs);
        s_emits = s_batches = s_tris = s_clipped = s_prepVerts = 0;
        s_ticks = s_prepTicks = 0;
    }
    return 1;
}

int Pc_WorldMesh_ChunkEmit(const s_IpdHeader* hdr, const void* vm, const void* wm, void* ot, int shift)
{
    return Wm_Emit(Wm_Map(hdr), vm, wm, ot, shift, NULL, 0.f, 0);
}

int Pc_WorldMesh_ItemEmit(const char* name, const void* vm, const void* wm,
                          const float center[3], float extent, int held)
{
    return Wm_Emit(Wm_Find(name, 1), vm, wm, &g_OrderingTable0[g_ActiveBufferIdx], 1, center, extent, held);
}

int Pc_WorldMesh_ItemEmitAt(const char* name, const void* vm, const void* wm,
                            float scale, const float offset[3], int held)
{
    WmChunk* c = Wm_Find(name, 1);
    float center[3], span = 0.f;
    int i;
    if (!c)
        return 0;
    for (i = 0; i < 3; i++)
    {
        span = fmaxf(span, c->max[i]-c->min[i]);
        center[i] = offset[i] + .5f*(c->max[i]+c->min[i])*scale;
    }
    return Wm_Emit(c, vm, wm, &g_OrderingTable0[g_ActiveBufferIdx], 1, center, span*scale, held);
}

void Pc_WorldMesh_ApplyLighting(u32 handle)
{
    int buf = (handle >> 16) & 1, i = handle & 0xffff;
    if (Pc_WorldMesh_IsHandle(handle) && i < s_drawCount[buf])
        GR_SetPbrTextures(s_draws[buf][i].normal, s_draws[buf][i].orm);
    else
        GR_SetPbrTextures(0, 0);
}

int Pc_WorldMesh_CastsShadow(u32 handle)
{
    int buf = (handle >> 16) & 1, i = handle & 0xffff;
    return i < s_drawCount[buf] && !s_draws[buf][i].noCast;
}

int Pc_WorldMesh_PrepareDraw(u32 handle, PcModernDrawBinding* binding)
{
    int buf = (handle >> 16) & 1, i = handle & 0xffff;
    WmDraw* d;
    float step, base;
    Uint64 t0;
    if (i >= s_drawCount[buf])
        return 0;
    d = &s_draws[buf][i];
    step = 2.f / fmaxf(1.f, PGXP_GetSzMax());
    base = 1.f;
    if (!g_PsxUsePgxp && g_currentOTBucketCount > 1)
    {
        base -= 2.f/(g_currentOTBucketCount-1);
        step = 2.f/(g_currentOTBucketCount-1)/(4 << d->shift);
    }
    t0 = SDL_GetPerformanceCounter();
    for (i = 0; i < d->vCount; i++)
        d->v[i].z = fmaxf(-1.f, fminf(1.f, base-d->v[i].vsz*step));
    Pc_ModernVertex_Upload(d->v, d->vCount);
    Pc_ModernVertex_UploadIndices(d->idx, d->iCount);
    s_prepTicks += SDL_GetPerformanceCounter() - t0;
    s_prepVerts += d->vCount;
    binding->textureId = d->texture;
    binding->texFormat = TF_32_BIT_RGBA;
    binding->vertexCount = d->vCount;
    binding->indexCount = d->iCount;
    binding->nativeWidth = binding->nativeHeight = 256;
    return 1;
}
