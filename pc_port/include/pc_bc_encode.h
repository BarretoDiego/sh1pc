/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef PC_BC_ENCODE_H
#define PC_BC_ENCODE_H

#include <stddef.h>

/* An RGBA8 image as a box-filtered mip chain, every level BC1 (alpha dropped)
 * or BC3, level 0 first and down to 4x4. NULL when a side is not a multiple of
 * 4 or on allocation failure. Free with free(). */
unsigned char* Pc_BcEncodeMips(const unsigned char* rgba, int w, int h, int bc3,
                               int* outLevels, size_t* outBytes);

/* Bytes of one level of a BCn image. */
size_t Pc_BcLevelBytes(int w, int h, int bc3);

/* GL thread. The extension is asked once. */
int Pc_BcSupported(void);
/* A texture from Pc_BcEncodeMips output; 0 on any GL error. GL thread. */
unsigned int Pc_BcCreateTexture(const unsigned char* data, int w, int h, int bc3, int levels);

#endif
