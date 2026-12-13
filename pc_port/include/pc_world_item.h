/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef PC_WORLD_ITEM_H
#define PC_WORLD_ITEM_H

struct _ModelHeader;
int Pc_WorldItem_Draw(const struct _ModelHeader* model, const void* view, const void* world, int heldId);
/* Left-hand support on a long gun's forend, in the right hand's bone frame (Q8),
 * matching where the GLB is drawn. Returns 0 for one-handed weapons. */
int Pc_WorldItem_HeldSupport(int itemId, float out[3]);

#endif
