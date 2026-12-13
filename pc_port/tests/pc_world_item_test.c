/* SPDX-License-Identifier: GPL-3.0-or-later */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "bodyprog/bodyprog.h"
#include "bodyprog/items.h"
#include "main/fileinfo.h"
#include "pc_config.h"
#include "pc_world_item.h"

s_PcConfig g_PcConfig;
s_MapOverlayHdr* g_pMapOverlayHeader;
static s_MapOverlayHdr s_header;
static char s_name[32];
static float s_center[3], s_extent, s_scale;
static int s_held, s_posed;

int Pc_WorldMesh_ItemEmit(const char* name, const void* view, const void* world,
                          const float center[3], float extent, int held)
{
    (void)view;
    (void)world;
    snprintf(s_name, sizeof(s_name), "%s", name);
    memcpy(s_center, center, sizeof(s_center));
    s_extent = extent;
    s_held = held;
    s_posed = 0;
    return 1;
}

int Pc_WorldMesh_ItemEmitAt(const char* name, const void* view, const void* world,
                            float scale, const float offset[3], int held)
{
    (void)view;
    (void)world;
    (void)offset;
    snprintf(s_name, sizeof(s_name), "%s", name);
    s_scale = scale;
    s_held = held;
    s_posed = 1;
    return 1;
}

void Fs_GetFileName(char* out, s32 file)
{
    const char* name = "UNQ20.TMD";
    switch (file)
    {
        case FILE_ITEM_UNQ21_TMD: name = "UNQ21.TMD"; break;
        case FILE_ITEM_UNQ22_TMD: name = "UNQ22.TMD"; break;
        case FILE_ITEM_UNQ40_TMD: name = "UNQ40.TMD"; break;
        case FILE_ITEM_UNQ80_TMD: name = "UNQ80.TMD"; break;
        case FILE_ITEM_UNQ81_TMD: name = "UNQ81.TMD"; break;
        case FILE_ITEM_UNQ82_TMD: name = "UNQ82.TMD"; break;
        case FILE_ITEM_UNQ83_TMD: name = "UNQ83.TMD"; break;
        case FILE_ITEM_UNQ84_TMD: name = "UNQ84.TMD"; break;
        case FILE_ITEM_UNQ85_TMD: name = "UNQ85.TMD"; break;
        case FILE_ITEM_UNQ86_TMD: name = "UNQ86.TMD"; break;
        case FILE_ITEM_UNQA0_TMD: name = "UNQA0.TMD"; break;
        case FILE_ITEM_UNQA1_TMD: name = "UNQA1.TMD"; break;
        case FILE_ITEM_UNQA2_TMD: name = "UNQA2.TMD"; break;
        case FILE_ITEM_UNQA3_TMD: name = "UNQA3.TMD"; break;
        case FILE_ITEM_UNQC0_TMD: name = "UNQC0.TMD"; break;
        case FILE_ITEM_UNQC1_TMD: name = "UNQC1.TMD"; break;
        case FILE_ITEM_UNQC2_TMD: name = "UNQC2.TMD"; break;
        case FILE_ITEM_UNQE0_TMD: name = "UNQE0.TMD"; break;
        case FILE_ITEM_UNQE1_TMD: name = "UNQE1.TMD"; break;
        case FILE_ITEM_UNQE2_TMD: name = "UNQE2.TMD"; break;
    }
    strcpy(out, name);
}

static void expect_draw(const char* modelName, int heldId, const char* expected, int expectedHeld, int posed)
{
    DVECTOR xy[2] = { { -2, -17 }, { 9, -6 } };
    s16 z[2] = { 24, 71 };
    s_MeshHeader mesh;
    s_ModelHeader model;
    MATRIX view = {{{4096, 0, 0}, {0, 4096, 0}, {0, 0, 4096}}, {0, 0, 0}}, world = view;

    memset(&mesh, 0, sizeof(mesh));
    memset(&model, 0, sizeof(model));
    strncpy(model.name.str, modelName, sizeof(model.name.str));
    model.meshCount = 1;
    model.meshHdrs = &mesh;
    mesh.vertexCount = 2;
    mesh.verticesXy = xy;
    mesh.verticesZ = z;
    s_name[0] = 0;
    printf("%s (%d) -> %s\n", modelName, heldId, expected);
    assert(Pc_WorldItem_Draw(&model, &view, &world, heldId) == 1);
    assert(strcmp(s_name, expected) == 0);
    assert(s_held == expectedHeld);
    assert(s_posed == posed);
    if (posed)
        assert(s_scale > 0.05f && s_scale < 0.6f);
    else
    {
        assert(s_extent == 47.0f);
        assert(s_center[0] == 3.5f && s_center[1] == -11.5f && s_center[2] == 47.5f);
    }
}

int main(void)
{
    static const struct { u8 item; const char* plm; const char* unq; } held[] = {
        { InvItemId_KitchenKnife, "KNIFE", "UNQ80" }, { InvItemId_SteelPipe, "PIPE", "UNQ81" },
        { InvItemId_Hammer, "HAMMER", "UNQ82" }, { InvItemId_Chainsaw, "CSAW", "UNQ83" },
        { InvItemId_Axe, "AXE", "UNQ84" }, { InvItemId_RockDrill, "DRILL", "UNQ85" },
        { InvItemId_Katana, "KATANA", "UNQ86" }, { InvItemId_Handgun, "HANDGUN", "UNQA0" },
        { InvItemId_HuntingRifle, "RIFLE", "UNQA1" }, { InvItemId_Shotgun, "SHOTGUN", "UNQA2" },
        { InvItemId_HyperBlaster, "HPRGUN", "UNQA3" },
    };
    static const struct { const char* lm; const char* unq; } world[] = {
        { "KNIFE_HI", "UNQ80" }, { "IRONPIPE", "UNQ81" },
        { "HAMMER_H", "UNQ82" }, { "CHAINSAW", "UNQ83" },
        { "DRILL_NE", "UNQ85" }, { "KATANA1_", "UNQ86" },
        { "GUN_HIDE", "UNQA2" }, { "SHOTGUN_", "UNQA2" },
        { "MAL5_21_", "UNQA1" }, { "BULLET_N", "UNQC0" },
        { "DRINK_NE", "UNQ21" }, { "AIDKIT_N", "UNQ20" },
        { "GAS_HIDE", "UNQE2" },
    };
    float support[3];
    int i;

    g_pMapOverlayHeader = &s_header;
    g_PcConfig.worldItems = 1;
    g_PcConfig.allowLooseFiles = 1;
    for (i = 0; i < (int)(sizeof(held) / sizeof(held[0])); i++)
        expect_draw(held[i].plm, held[i].item, held[i].unq, 1, 1);
    for (i = 0; i < (int)(sizeof(world) / sizeof(world[0])); i++)
        expect_draw(world[i].lm, NO_VALUE, world[i].unq, 0, 1);
    expect_draw("UNQ40", InvItemId_LobbyKey, "UNQ40", 1, 0);
    expect_draw("SOFA_HID", NO_VALUE, "SOFA_HID", 0, 0);
    assert(Pc_WorldItem_HeldSupport(InvItemId_HuntingRifle, support) && support[2] > 80.f);
    assert(Pc_WorldItem_HeldSupport(InvItemId_Shotgun, support) && support[2] > 100.f);
    assert(!Pc_WorldItem_HeldSupport(InvItemId_Handgun, support));
    return 0;
}
