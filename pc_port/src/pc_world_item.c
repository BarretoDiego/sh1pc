/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <math.h>
#include <string.h>
#include "game.h"
#include "bodyprog/bodyprog.h"
#include "bodyprog/items.h"
#include "main/fileinfo.h"
#include "pc_item_unq.h"
#include "pc_config.h"
#include "pc_world_item.h"
#include "pc_world_mesh.h"

/* The UNQ GLBs are authored for the inventory (long axis +X, glTF up), while the
 * PLM/LM they replace lie at their own angles, so a box fit alone lays a weapon
 * across the palm or a box on its side. Each row maps the GLB, in the game frame
 * the loader converts it to, into the replaced model's frame: local = s*R*glb + t.
 * Rows without an LM name are held in HarryBone_RightHand. Values come from
 * tools/itemgen/held_fit.py (ICP against the disc model; the handgun and shotgun
 * PLMs are only the slide box, so those are anchored on its rear top). */
typedef struct
{
    char lm[9];
    u8 id;
    s16 r[3][3];
    float s, t[3], support[2];
} s_ItemPose;

static const s_ItemPose s_Poses[] = {
    {"", InvItemId_KitchenKnife, {{52, 267, -4087}, {-4085, 294, -33}, {291, 4077, 270}}, 0.09123f, {3.10f, -35.36f, 29.09f}},
    {"", InvItemId_SteelPipe, {{363, 4048, -511}, {-2279, 626, 3345}, {3384, -12, 2307}}, 0.29926f, {6.37f, -61.11f, 104.76f}},
    {"", InvItemId_Hammer, {{-2, -127, -4094}, {-2346, 3356, -103}, {3358, 2344, -75}}, 0.38562f, {2.57f, -63.13f, 119.24f}},
    {"", InvItemId_Chainsaw, {{150, 371, -4076}, {-1409, 3835, 297}, {3843, 1391, 269}}, 0.33343f, {-0.78f, -27.82f, 116.24f}},
    {"", InvItemId_Axe, {{-12, 19, -4096}, {-4024, 766, 15}, {766, 4024, 16}}, 0.27430f, {2.98f, -77.78f, 48.89f}},
    {"", InvItemId_RockDrill, {{15, 50, -4096}, {-769, 4023, 46}, {4023, 769, 24}}, 0.34118f, {3.21f, -7.87f, 126.24f}},
    {"", InvItemId_Katana, {{47, 245, -4088}, {-4054, 588, -11}, {586, 4046, 249}}, 0.37072f, {3.06f, -98.38f, 33.17f}},
    {"", InvItemId_Handgun, {{0, 0, -4096}, {0, 4096, 0}, {4096, 0, 0}}, 0.12240f, {3.50f, -2.90f, 44.05f}},
    {"", InvItemId_HuntingRifle, {{2, -12, -4096}, {147, 4093, -12}, {4093, -147, 2}}, 0.37701f, {0.97f, -18.36f, 79.87f}, {0.15f, 0.f}},
    {"", InvItemId_Shotgun, {{0, 0, -4096}, {0, 4096, 0}, {4096, 0, 0}}, 0.36509f, {3.50f, -0.25f, 67.46f}, {0.55f, 0.f}},
    {"", InvItemId_HyperBlaster, {{29, 12, -4096}, {-944, 3986, 5}, {3986, 944, 31}}, 0.18917f, {-1.08f, -9.88f, 49.34f}},
    /* World pickups: only LM names that a single pickup uses. */
    {"KNIFE_HI", InvItemId_KitchenKnife, {{0, 4096, 0}, {0, 0, 4096}, {4096, 0, 0}}, 0.07865f, {-1.83f, -1.28f, -7.59f}},
    {"IRONPIPE", InvItemId_SteelPipe, {{0, 4096, 0}, {0, 0, 4096}, {4096, 0, 0}}, 0.37820f, {-0.69f, 2.91f, -6.38f}},
    {"HAMMER_H", InvItemId_Hammer, {{0, 4096, 0}, {0, 0, 4096}, {4096, 0, 0}}, 0.49877f, {9.94f, 0.09f, -1.92f}},
    {"CHAINSAW", InvItemId_Chainsaw, {{4096, 0, 0}, {0, 4096, 0}, {0, 0, 4096}}, 0.40289f, {33.19f, -31.11f, -4.34f}},
    {"DRILL_NE", InvItemId_RockDrill, {{0, 4096, 0}, {0, 0, 4096}, {4096, 0, 0}}, 0.33776f, {12.12f, 0.53f, -5.75f}},
    {"KATANA1_", InvItemId_Katana, {{-4086, 281, 21}, {251, 3766, -1591}, {-128, -1586, -3774}}, 0.38921f, {-1.53f, -8.24f, 3.50f}},
    {"GUN_HIDE", InvItemId_Shotgun, {{4096, 0, 0}, {0, 0, 4096}, {0, -4096, 0}}, 0.26474f, {4.57f, -3.02f, 6.18f}},
    {"SHOTGUN_", InvItemId_Shotgun, {{0, -4096, 0}, {0, 0, 4096}, {-4096, 0, 0}}, 0.31416f, {-7.51f, -3.10f, -0.34f}},
    {"MAL5_21_", InvItemId_HuntingRifle, {{0, 0, -4096}, {0, 4096, 0}, {4096, 0, 0}}, 0.37660f, {-1.12f, -18.24f, 79.12f}},
    {"AIDKIT_N", InvItemId_FirstAidKit, {{4096, 0, 0}, {0, 0, 4096}, {0, -4096, 0}}, 0.15030f, {0.10f, -9.91f, 3.53f}},
    {"DRINK_NE", InvItemId_HealthDrink, {{3559, -32, 2027}, {31, 4096, 11}, {-2027, 6, 3559}}, 0.08987f, {0.80f, -24.47f, 0.10f}},
    {"AMPULE_N", InvItemId_Ampoule, {{3362, 0, 2339}, {8, 4096, -12}, {-2339, 15, 3362}}, 0.10706f, {0.06f, -27.04f, 0.02f}},
    {"BULLET_N", InvItemId_HandgunBullets, {{4096, 0, 0}, {0, 0, 4096}, {0, -4096, 0}}, 0.10006f, {-0.31f, -11.46f, 0.08f}},
    {"SHELL_NE", InvItemId_RifleShells, {{-4096, 0, 0}, {0, 0, 4096}, {0, 4096, 0}}, 0.09041f, {0.03f, -11.53f, 0.07f}},
    {"SHOT_NEA", InvItemId_ShotgunShells, {{4096, 0, 0}, {0, 0, 4096}, {0, -4096, 0}}, 0.09686f, {-0.70f, -10.38f, -0.15f}},
    {"GAS_HIDE", InvItemId_GasolineTank, {{-4096, 0, 0}, {0, 4096, 0}, {0, 0, -4096}}, 0.30935f, {1.52f, -76.17f, -0.02f}},
};

static const s_ItemPose* Pose_Find(const char* lm, int id)
{
    int i;
    for (i = 0; i < ARRAY_SIZE(s_Poses); i++)
        if (lm ? !strcmp(s_Poses[i].lm, lm) : (!s_Poses[i].lm[0] && s_Poses[i].id == id))
            return &s_Poses[i];
    return NULL;
}

static void Pose_Rotate(MATRIX* out, const MATRIX* in, const s16 r[3][3])
{
    int i, j;
    *out = *in;
    for (i = 0; i < 3; i++)
        for (j = 0; j < 3; j++)
            out->m[i][j] = (in->m[i][0]*r[0][j] + in->m[i][1]*r[1][j] + in->m[i][2]*r[2][j]) >> 12;
}

static int Item_Name(const s_ModelHeader* model, int heldId, char name[32], const s_ItemPose** pose)
{
    int i, id = heldId, file;
    *pose = NULL;
    if (heldId == NO_VALUE)
    {
        memcpy(name, model->name.str, 8);
        name[8] = 0;
        for (i = 0; name[i]; i++)
            if (!((name[i] >= 'A' && name[i] <= 'Z') || (name[i] >= '0' && name[i] <= '9') || name[i] == '_'))
                return 0;
        if (!(*pose = Pose_Find(name, 0)))
            return name[0] && strncmp(name, "UNQ", 3);
        id = (*pose)->id;
    }
    else
        *pose = Pose_Find(NULL, heldId);
    file = Pc_ItemUnq_FromItemId(id);
    if (file == FILE_ITEM_UNQ20_TMD && id != InvItemId_FirstAidKit)
        return 0;
    Fs_GetFileName(name, file);
    name[5] = 0;
    return !strncmp(name, "UNQ", 3);
}

int Pc_WorldItem_HeldSupport(int itemId, float out[3])
{
    const s_ItemPose* p = Pose_Find(NULL, itemId);
    float g[3];
    int i;
    if (!p || (p->support[0] == 0.f && p->support[1] == 0.f))
        return 0;
    g[0] = p->support[0]*256.f;
    g[1] = -p->support[1]*256.f;
    g[2] = 0.f;
    for (i = 0; i < 3; i++)
        out[i] = p->s*(p->r[i][0]*g[0] + p->r[i][1]*g[1] + p->r[i][2]*g[2])/4096.f + p->t[i];
    return 1;
}

int Pc_WorldItem_Draw(const s_ModelHeader* model, const void* view, const void* world, int heldId)
{
    char name[32];
    const s_ItemPose* pose;
    float lo[3] = {32768,32768,32768}, hi[3] = {-32768,-32768,-32768};
    float center[3], extent = 0.f;
    int i, j, k;

    if (!g_PcConfig.worldItems || !g_PcConfig.allowLooseFiles || !model || !model->meshHdrs ||
        !Item_Name(model, heldId, name, &pose))
        return 0;
    if (pose)
    {
        MATRIX vm, wm;
        float offset[3];
        if (!view || !world)
            return 0;
        Pose_Rotate(&vm, view, pose->r);
        Pose_Rotate(&wm, world, pose->r);
        for (i = 0; i < 3; i++)
            offset[i] = (pose->r[0][i]*pose->t[0] + pose->r[1][i]*pose->t[1] + pose->r[2][i]*pose->t[2])/4096.f;
        return Pc_WorldMesh_ItemEmitAt(name, &vm, &wm, pose->s, offset, heldId != NO_VALUE);
    }
    for (i = 0; i < model->meshCount; i++)
    {
        const s_MeshHeader* mesh = &model->meshHdrs[i];
        if (!mesh->verticesXy || !mesh->verticesZ)
            return 0;
        for (j = 0; j < mesh->vertexCount; j++)
        {
            float p[3] = {mesh->verticesXy[j].vx, mesh->verticesXy[j].vy, mesh->verticesZ[j]};
            for (k = 0; k < 3; k++)
            {
                lo[k] = fminf(lo[k], p[k]);
                hi[k] = fmaxf(hi[k], p[k]);
            }
        }
    }
    for (k = 0; k < 3; k++)
    {
        center[k] = (lo[k]+hi[k])*.5f;
        extent = fmaxf(extent, hi[k]-lo[k]);
    }
    return extent > 0.f && Pc_WorldMesh_ItemEmit(name, view, world, center, extent, heldId != NO_VALUE);
}
