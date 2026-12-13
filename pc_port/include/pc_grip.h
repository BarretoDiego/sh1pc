/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef PC_GRIP_H
#define PC_GRIP_H
#include "game.h"

#define PC_GRIP_MAP 256

void Pc_GripRememberObjects(void);
void Pc_GripPickup(int id);
void Pc_GripBegin(const GsCOORDINATE2* coords);
int  Pc_GripBone(int bone, MATRIX* world, MATRIX* view);
float Pc_GripCurl(int side, float fallback);
void Pc_GripEnd(void);

#endif
