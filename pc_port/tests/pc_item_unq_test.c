/* SPDX-License-Identifier: GPL-3.0-or-later */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "bodyprog/bodyprog.h"
#include "bodyprog/items.h"
#include "main/fileinfo.h"
#include "pc_item_unq.h"

s_MapOverlayHdr* g_pMapOverlayHeader;
static s_MapOverlayHdr s_header;

int main(void)
{
    static const struct { u8 item; s32 file; } expected[] = {
        { InvItemId_FirstAidKit,   FILE_ITEM_UNQ20_TMD },
        { InvItemId_LobbyKey,      FILE_ITEM_UNQ40_TMD },
        { InvItemId_KitchenKnife,  FILE_ITEM_UNQ80_TMD },
        { InvItemId_SteelPipe,     FILE_ITEM_UNQ81_TMD },
        { InvItemId_Hammer,        FILE_ITEM_UNQ82_TMD },
        { InvItemId_Chainsaw,      FILE_ITEM_UNQ83_TMD },
        { InvItemId_Axe,           FILE_ITEM_UNQ84_TMD },
        { InvItemId_RockDrill,     FILE_ITEM_UNQ85_TMD },
        { InvItemId_Katana,        FILE_ITEM_UNQ86_TMD },
        { InvItemId_Handgun,       FILE_ITEM_UNQA0_TMD },
        { InvItemId_HuntingRifle,  FILE_ITEM_UNQA1_TMD },
        { InvItemId_Shotgun,       FILE_ITEM_UNQA2_TMD },
        { InvItemId_HyperBlaster,  FILE_ITEM_UNQA3_TMD },
        { InvItemId_HandgunBullets, FILE_ITEM_UNQC0_TMD },
        { InvItemId_RifleShells,    FILE_ITEM_UNQC1_TMD },
        { InvItemId_ShotgunShells,  FILE_ITEM_UNQC2_TMD },
        { InvItemId_Flashlight,     FILE_ITEM_UNQE0_TMD },
        { InvItemId_PocketRadio,    FILE_ITEM_UNQE1_TMD },
        { InvItemId_GasolineTank,   FILE_ITEM_UNQE2_TMD },
    };
    int i;

    g_pMapOverlayHeader = &s_header;
    memset(&s_header, 0, sizeof(s_header));
    for (i = 0; i < (int)(sizeof(expected) / sizeof(expected[0])); i++)
    {
        printf("item %u -> file %d\n", (unsigned)expected[i].item, expected[i].file);
        assert(Pc_ItemUnq_FromItemId(expected[i].item) == expected[i].file);
    }

    static u8 loadable[1];
    s_header.loadableItems = loadable;
    s_header.loadableItems[0] = InvItemId_HouseKey;
    Pc_ItemUnq_SetRequestedItemId(InvItemId_LobbyKey);
    assert(Pc_ItemUnq_TakeRequestedItemId(0) == InvItemId_LobbyKey);
    assert(Pc_ItemUnq_TakeRequestedItemId(0) == InvItemId_HouseKey);
    return 0;
}
