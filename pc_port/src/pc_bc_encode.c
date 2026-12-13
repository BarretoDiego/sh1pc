/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "pc_bc_encode.h"
#include "sh_log.h"

#include <PsyX/common/glad.h>
#include <PsyX/PsyX_backend.h>

#ifndef GL_COMPRESSED_RGB_S3TC_DXT1_EXT
#define GL_COMPRESSED_RGB_S3TC_DXT1_EXT 0x83F0
#endif
#ifndef GL_COMPRESSED_RGBA_S3TC_DXT5_EXT
#define GL_COMPRESSED_RGBA_S3TC_DXT5_EXT 0x83F3
#endif
#ifndef GL_NUM_EXTENSIONS
#define GL_NUM_EXTENSIONS 0x821D
#endif
#ifndef GL_TEXTURE_MAX_LEVEL
#define GL_TEXTURE_MAX_LEVEL 0x813D
#endif

typedef struct
{
    float c[16][3];
} BcBlock;

static unsigned Bc_To565(const float* c)
{
    int r = (int)(fminf(255.f, fmaxf(0.f, c[0])) * 31.f / 255.f + .5f);
    int g = (int)(fminf(255.f, fmaxf(0.f, c[1])) * 63.f / 255.f + .5f);
    int b = (int)(fminf(255.f, fmaxf(0.f, c[2])) * 31.f / 255.f + .5f);
    return (unsigned)(r << 11 | g << 5 | b);
}

static void Bc_From565(unsigned v, float* c)
{
    c[0] = (float)(((v >> 11) & 31) * 255 / 31);
    c[1] = (float)(((v >> 5) & 63) * 255 / 63);
    c[2] = (float)((v & 31) * 255 / 31);
}

/* Picks each texel's palette entry; returns the block's squared error. */
static float Bc_Indices(const BcBlock* b, unsigned c0, unsigned c1, unsigned* bits)
{
    float pal[4][3], err = 0.f;
    int i, k;
    Bc_From565(c0, pal[0]);
    Bc_From565(c1, pal[1]);
    for (k = 0; k < 3; k++)
    {
        pal[2][k] = (2.f * pal[0][k] + pal[1][k]) / 3.f;
        pal[3][k] = (pal[0][k] + 2.f * pal[1][k]) / 3.f;
    }
    *bits = 0;
    for (i = 0; i < 16; i++)
    {
        float best = 1e30f;
        int bi = 0, p;
        for (p = 0; p < 4; p++)
        {
            float dr = b->c[i][0] - pal[p][0], dg = b->c[i][1] - pal[p][1], db = b->c[i][2] - pal[p][2];
            float d = dr * dr + dg * dg + db * db;
            if (d < best)
            {
                best = d;
                bi = p;
            }
        }
        err += best;
        *bits |= (unsigned)bi << (2 * i);
    }
    return err;
}

/* c0 > c1 keeps the block in four-colour mode, which BC3 assumes anyway. */
static void Bc_Order(unsigned* c0, unsigned* c1, unsigned* bits)
{
    if (*c0 < *c1)
    {
        unsigned t = *c0;
        *c0 = *c1;
        *c1 = t;
        *bits ^= 0x55555555u;
    }
    else if (*c0 == *c1)
        *bits = 0;
}

static void Bc_EncodeColor(const BcBlock* b, unsigned char* out)
{
    float mean[3] = {0, 0, 0}, cov[6] = {0, 0, 0, 0, 0, 0}, axis[3], lo = 1e30f, hi = -1e30f, e[2][3];
    unsigned c0, c1, bits, bits2;
    float err;
    int i, k, it;
    for (i = 0; i < 16; i++)
        for (k = 0; k < 3; k++)
            mean[k] += b->c[i][k] / 16.f;
    for (i = 0; i < 16; i++)
    {
        float d[3] = {b->c[i][0] - mean[0], b->c[i][1] - mean[1], b->c[i][2] - mean[2]};
        cov[0] += d[0] * d[0];
        cov[1] += d[0] * d[1];
        cov[2] += d[0] * d[2];
        cov[3] += d[1] * d[1];
        cov[4] += d[1] * d[2];
        cov[5] += d[2] * d[2];
    }
    axis[0] = axis[1] = axis[2] = 1.f;
    for (it = 0; it < 6; it++)
    {
        float x = cov[0] * axis[0] + cov[1] * axis[1] + cov[2] * axis[2];
        float y = cov[1] * axis[0] + cov[3] * axis[1] + cov[4] * axis[2];
        float z = cov[2] * axis[0] + cov[4] * axis[1] + cov[5] * axis[2];
        float n = fmaxf(fabsf(x), fmaxf(fabsf(y), fabsf(z)));
        if (n < 1e-6f)
            break;
        axis[0] = x / n;
        axis[1] = y / n;
        axis[2] = z / n;
    }
    {
        float n = sqrtf(axis[0] * axis[0] + axis[1] * axis[1] + axis[2] * axis[2]);
        for (k = 0; k < 3; k++)
            axis[k] /= n;
    }
    for (i = 0; i < 16; i++)
    {
        float t = (b->c[i][0] - mean[0]) * axis[0] + (b->c[i][1] - mean[1]) * axis[1] + (b->c[i][2] - mean[2]) * axis[2];
        lo = fminf(lo, t);
        hi = fmaxf(hi, t);
    }
    /* A slight inset: the extremes are rarely worth a whole palette entry. */
    {
        float inset = (hi - lo) / 16.f;
        lo += inset;
        hi -= inset;
    }
    for (k = 0; k < 3; k++)
    {
        e[0][k] = mean[k] + axis[k] * hi;
        e[1][k] = mean[k] + axis[k] * lo;
    }
    c0 = Bc_To565(e[0]);
    c1 = Bc_To565(e[1]);
    err = Bc_Indices(b, c0, c1, &bits);

    /* One least-squares refit of both endpoints to the chosen indices. */
    {
        static const float w0[4] = {1.f, 0.f, 2.f / 3.f, 1.f / 3.f};
        float aa = 0, bb = 0, ab = 0, ax[3] = {0, 0, 0}, bx[3] = {0, 0, 0}, det;
        for (i = 0; i < 16; i++)
        {
            float a = w0[(bits >> (2 * i)) & 3], c = 1.f - a;
            aa += a * a;
            bb += c * c;
            ab += a * c;
            for (k = 0; k < 3; k++)
            {
                ax[k] += a * b->c[i][k];
                bx[k] += c * b->c[i][k];
            }
        }
        det = aa * bb - ab * ab;
        if (fabsf(det) > 1e-4f)
        {
            float n0[3], n1[3], err2;
            unsigned d0, d1;
            for (k = 0; k < 3; k++)
            {
                n0[k] = (ax[k] * bb - bx[k] * ab) / det;
                n1[k] = (bx[k] * aa - ax[k] * ab) / det;
            }
            d0 = Bc_To565(n0);
            d1 = Bc_To565(n1);
            err2 = Bc_Indices(b, d0, d1, &bits2);
            if (err2 < err)
            {
                c0 = d0;
                c1 = d1;
                bits = bits2;
            }
        }
    }
    Bc_Order(&c0, &c1, &bits);
    out[0] = (unsigned char)c0;
    out[1] = (unsigned char)(c0 >> 8);
    out[2] = (unsigned char)c1;
    out[3] = (unsigned char)(c1 >> 8);
    for (i = 0; i < 4; i++)
        out[4 + i] = (unsigned char)(bits >> (8 * i));
}

static void Bc_EncodeAlpha(const unsigned char a[16], unsigned char* out)
{
    int lo = 255, hi = 0, i, p;
    unsigned long long bits = 0;
    int pal[8];
    for (i = 0; i < 16; i++)
    {
        lo = a[i] < lo ? a[i] : lo;
        hi = a[i] > hi ? a[i] : hi;
    }
    out[0] = (unsigned char)hi;
    out[1] = (unsigned char)lo;
    pal[0] = hi;
    pal[1] = lo;
    for (p = 2; p < 8; p++)
        pal[p] = ((8 - p) * hi + (p - 1) * lo) / 7;
    for (i = 0; hi > lo && i < 16; i++)
    {
        int best = 1 << 30, bi = 0;
        for (p = 0; p < 8; p++)
        {
            int d = abs(a[i] - pal[p]);
            if (d < best)
            {
                best = d;
                bi = p;
            }
        }
        bits |= (unsigned long long)bi << (3 * i);
    }
    for (i = 0; i < 6; i++)
        out[2 + i] = (unsigned char)(bits >> (8 * i));
}

size_t Pc_BcLevelBytes(int w, int h, int bc3)
{
    return (size_t)((w + 3) / 4) * (size_t)((h + 3) / 4) * (bc3 ? 16u : 8u);
}

static void Bc_EncodeLevel(const unsigned char* rgba, int w, int h, int bc3, unsigned char* out)
{
    int bx, by, x, y;
    for (by = 0; by < h; by += 4)
        for (bx = 0; bx < w; bx += 4)
        {
            BcBlock b;
            unsigned char a[16];
            for (y = 0; y < 4; y++)
                for (x = 0; x < 4; x++)
                {
                    const unsigned char* p = rgba + ((size_t)(by + y) * w + bx + x) * 4;
                    b.c[y * 4 + x][0] = p[0];
                    b.c[y * 4 + x][1] = p[1];
                    b.c[y * 4 + x][2] = p[2];
                    a[y * 4 + x] = p[3];
                }
            if (bc3)
            {
                Bc_EncodeAlpha(a, out);
                out += 8;
            }
            Bc_EncodeColor(&b, out);
            out += 8;
        }
}

unsigned char* Pc_BcEncodeMips(const unsigned char* rgba, int w, int h, int bc3,
                               int* outLevels, size_t* outBytes)
{
    size_t total = 0;
    int levels = 0, lw = w, lh = h;
    unsigned char *out, *cur, *next = NULL;
    const unsigned char* src = rgba;
    if (!rgba || w < 4 || h < 4 || w % 4 || h % 4)
        return NULL;
    while (lw >= 4 && lh >= 4 && lw % 4 == 0 && lh % 4 == 0)
    {
        total += Pc_BcLevelBytes(lw, lh, bc3);
        levels++;
        lw >>= 1;
        lh >>= 1;
    }
    out = malloc(total);
    cur = malloc((size_t)(w / 2) * (size_t)(h / 2) * 4 + 4);
    if (!out || !cur)
    {
        free(out);
        free(cur);
        return NULL;
    }
    next = cur;
    lw = w;
    lh = h;
    total = 0;
    for (int l = 0; l < levels; l++)
    {
        Bc_EncodeLevel(src, lw, lh, bc3, out + total);
        total += Pc_BcLevelBytes(lw, lh, bc3);
        if (l + 1 < levels)
        {
            int nw = lw / 2, nh = lh / 2, x, y, k;
            /* Halving in place is safe: each output texel lies at or before
             * the first of the four it reads. */
            for (y = 0; y < nh; y++)
                for (x = 0; x < nw; x++)
                    for (k = 0; k < 4; k++)
                    {
                        const unsigned char* s = src + ((size_t)(2 * y) * lw + 2 * x) * 4 + k;
                        next[((size_t)y * nw + x) * 4 + k] =
                            (unsigned char)((s[0] + s[4] + s[(size_t)lw * 4] + s[(size_t)lw * 4 + 4] + 2) >> 2);
                    }
            src = next;
            lw = nw;
            lh = nh;
        }
    }
    free(cur);
    *outLevels = levels;
    *outBytes = total;
    return out;
}

int Pc_BcSupported(void)
{
    static int s_checked, s_ok;
    GLint n = 0, i;
    if (s_checked)
        return s_ok;
    s_checked = 1;
    if (glGetStringi == NULL || glCompressedTexImage2D == NULL)
        return 0;
    glGetIntegerv(GL_NUM_EXTENSIONS, &n);
    for (i = 0; i < n && !s_ok; i++)
    {
        const char* e = (const char*)glGetStringi(GL_EXTENSIONS, (GLuint)i);
        s_ok = e != NULL && (strcmp(e, "GL_EXT_texture_compression_s3tc") == 0 ||
                             strcmp(e, "GL_NV_texture_compression_s3tc") == 0);
    }
    SH_DBG("[BCENC] S3TC (BC1/BC3): %s", s_ok ? "supported" : "not supported, world textures stay RGBA8");
    return s_ok;
}

unsigned int Pc_BcCreateTexture(const unsigned char* data, int w, int h, int bc3, int levels)
{
    GLenum fmt = bc3 ? GL_COMPRESSED_RGBA_S3TC_DXT5_EXT : GL_COMPRESSED_RGB_S3TC_DXT1_EXT;
    GLuint tex = 0;
    int l;
    size_t off = 0;
    glGenTextures(1, &tex);
    if (tex == 0)
        return 0;
    glBindTexture(GL_TEXTURE_2D, tex);
    while (glGetError() != GL_NO_ERROR) { }
    for (l = 0; l < levels; l++)
    {
        size_t bytes = Pc_BcLevelBytes(w >> l, h >> l, bc3);
        glCompressedTexImage2D(GL_TEXTURE_2D, l, fmt, w >> l, h >> l, 0, (GLsizei)bytes, data + off);
        off += bytes;
    }
    if (glGetError() != GL_NO_ERROR)
    {
        glBindTexture(GL_TEXTURE_2D, 0);
        glDeleteTextures(1, &tex);
        return 0;
    }
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, levels - 1);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, levels > 1 ? GL_LINEAR_MIPMAP_LINEAR : GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    {
        extern void GR_NoteTextureMips(unsigned int tex, int hasMips);
        GR_NoteTextureMips(tex, levels > 1);
    }
    glBindTexture(GL_TEXTURE_2D, 0);
    return tex;
}
