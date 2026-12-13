/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef PC_WORLD_MESH_H
#define PC_WORLD_MESH_H

/* Map chunk replacement from a loose glTF.
 *
 * With world_mesh = 1 and allow_loose_files = 1, a chunk whose IPD name has a
 * sibling gamedata/load/BG/<NAME>.glb (the file tools/ipd2gltf.py writes) is
 * drawn from that file instead of its stock model instances. The glTF holds
 * the chunk in world space (glTF = (x, -y, -z) / 256 of the game's units, the
 * chunk at its cell origin), so it is projected with the camera's view matrix
 * alone and sorted into the same ordering table the stock geometry uses.
 * A missing, unreadable or oversized file leaves the stock chunk untouched. */

#include "game.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct _IpdHeader s_IpdHeader;
typedef struct PcModernDrawBinding PcModernDrawBinding;

/* Draw handles of this module carry both of these bits. */
#define PC_WORLD_HANDLE_MASK 0xC0000000u

static inline int Pc_WorldMesh_IsHandle(u32 handle)
{
    return (handle & PC_WORLD_HANDLE_MASK) == PC_WORLD_HANDLE_MASK;
}

void Pc_WorldMesh_BeginFrame(void);
int  Pc_WorldMesh_ChunkActive(const s_IpdHeader* ipdHdr);
int  Pc_WorldMesh_ChunkEmit(const s_IpdHeader* ipdHdr, const void* viewMat, const void* worldMat, void* ot, int shift);
int  Pc_WorldMesh_HasBillboard(const s_IpdHeader* ipdHdr, int buffer, int slot);
int  Pc_WorldMesh_ItemEmit(const char* name, const void* viewMat, const void* worldMat,
                           const float center[3], float extent, int held);
/* Places the GLB at glb*scale + offset in the model frame instead of fitting its box. */
int  Pc_WorldMesh_ItemEmitAt(const char* name, const void* viewMat, const void* worldMat,
                             float scale, const float offset[3], int held);
int  Pc_WorldMesh_PrepareDraw(u32 handle, PcModernDrawBinding* binding);
int  Pc_WorldMesh_CastsShadow(u32 handle);
/* Binds a world draw's normal and ORM maps, or switches them off for any other
 * handle: they are program state and would stay on for the next mesh. */
void Pc_WorldMesh_ApplyLighting(u32 handle);

#ifdef __cplusplus
}
#endif

#endif
