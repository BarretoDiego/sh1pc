/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <math.h>
#include <string.h>
#include "game.h"
#include "bodyprog/bodyprog.h"
#include "bodyprog/player.h"
#include "bodyprog/items.h"
#include "pc_config.h"
#include "pc_grip.h"
#include "pc_item_unq.h"
#include "pc_skin_chara.h"
#include "pc_world_mesh.h"
#include "main/fileinfo.h"
#include "sh_log.h"
#include "bodyprog/screen/screen_fade.h"

typedef struct { float x, y, z; } Vec;
typedef struct { MATRIX world; Vec pos; float center[3], extent; char name[8]; } Target;
static Target s_objects[WORLD_OBJECT_COUNT_MAX];
static int s_count, s_map;
static MATRIX s_pose[HarryBone_Count];
static int s_active, s_held;
static float s_support;
static struct {
    MATRIX world;
    Vec pos;
    int id, map, hand, grabbed;
    float time, wait, curl, fade, center[3], extent, rel[3][3];
    char prop[16];
} s_pickup;

static Vec add(Vec a, Vec b) { return (Vec){a.x+b.x, a.y+b.y, a.z+b.z}; }
static Vec sub(Vec a, Vec b) { return (Vec){a.x-b.x, a.y-b.y, a.z-b.z}; }
static Vec mul(Vec a, float s) { return (Vec){a.x*s, a.y*s, a.z*s}; }
static float dot(Vec a, Vec b) { return a.x*b.x + a.y*b.y + a.z*b.z; }
static Vec cross(Vec a, Vec b) { return (Vec){a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x}; }
static float length(Vec a) { return sqrtf(dot(a,a)); }
static Vec unit(Vec a) { return mul(a, 1.f/fmaxf(length(a), .00001f)); }
static Vec mix(Vec a, Vec b, float t) { return add(a, mul(sub(b,a),t)); }
static float smooth(float x)
{
    x = fminf(1.f, fmaxf(0.f, x));
    return x*x*(3.f-2.f*x);
}

static Vec pos(int i)
{
    return (Vec){s_pose[i].t[0], s_pose[i].t[1], s_pose[i].t[2]};
}

static void move(int i, Vec p)
{
    s_pose[i].t[0] = lroundf(p.x);
    s_pose[i].t[1] = lroundf(p.y);
    s_pose[i].t[2] = lroundf(p.z);
}

static Vec axis(int i, int j)
{
    return unit((Vec){s_pose[i].m[0][j], s_pose[i].m[1][j], s_pose[i].m[2][j]});
}

static Vec rotate(Vec v, Vec n, float angle)
{
    float c = cosf(angle);
    return add(add(mul(v,c), mul(cross(n,v),sinf(angle))), mul(n,dot(n,v)*(1.f-c)));
}

static void turn(int i, Vec n, float angle)
{
    MATRIX* m = &s_pose[i];
    for (int j = 0; j < 3; ++j)
    {
        Vec v = rotate((Vec){m->m[0][j],m->m[1][j],m->m[2][j]}, n, angle);
        m->m[0][j] = lroundf(v.x);
        m->m[1][j] = lroundf(v.y);
        m->m[2][j] = lroundf(v.z);
    }
}

static void aim(int i, Vec from, Vec to, float limit)
{
    Vec n = cross(from,to);
    float d = length(n);
    if (d > .00001f)
        turn(i, mul(n,1.f/d), fminf(limit,atan2f(d,dot(from,to))));
}

/* A flexão segue o plano da pose original. Quando o membro está quase
 * reto, o polo anatômico evita a troca de lado por arredondamento Q8. */
static void solve(int i, Vec base, Vec goal, Vec pole, float weight, int follow)
{
    Vec a = pos(i), b = pos(i+1), c = pos(i+2);
    float l = length(sub(b,a)), r = length(sub(c,b));
    Vec ray = sub(mix(c,goal,weight),base);
    if (l < 2.f || r < 2.f || length(ray) < .1f || weight <= 0.f)
        return;
    Vec n = unit(ray);
    float d = fminf(l+r-.01f, fmaxf(fabsf(l-r)+.01f,length(ray)));
    float x = (l*l-r*r+d*d)/(2.f*d);
    Vec bend = add(sub(b,a),mul(pole,weight*32.f));
    bend = sub(bend,mul(n,dot(bend,n)));
    if (length(bend) < .01f)
        bend = cross(n,axis(i,0));
    Vec joint = add(base,add(mul(n,x),mul(unit(bend),sqrtf(fmaxf(0.f,l*l-x*x)))));
    Vec end = add(base,mul(n,d));
    aim(i,sub(b,a),sub(joint,base),3.142f);
    aim(i+1,sub(c,b),sub(end,joint),3.142f);
    if (follow)
        aim(i+2,sub(c,b),sub(end,joint),3.142f);
    move(i,base);
    move(i+1,joint);
    move(i+2,end);
}

static int pickupModel(const char name[8])
{
    static const char names[][8] = {"AIDKIT_N","DRINK_NE","AMPULE_N","BULLET_N","SHELL_NE",
                                    "SHOT_NEA","MAP_HIDE","MAP_NEAR","KEY_HIDE","KEY_NEAR"};
    for (int i = 0; i < ARRAY_SIZE(names); ++i)
        if (!memcmp(name,names[i],8))
            return 1;
    return 0;
}

/* O diálogo suspende o mundo e pode descarregar o overlay. Só copiamos
 * os valores do último lote visível, nunca ponteiros para o mapa. */
void Pc_GripRememberObjects(void)
{
    if (!g_PcConfig.naturalGrip || !g_SavegamePtr || g_SysWork.sysState != SysState_Gameplay)
        return;
    s_count = 0;
    s_map = g_SavegamePtr->mapIdx;
    for (int i = 0; i < g_WorldGfxWork.objectCount && i < WORLD_OBJECT_COUNT_MAX; ++i)
    {
        const s_WorldObject* obj = &g_WorldGfxWork.objects[i];
        const s_ModelHeader* model = obj->model ? obj->model->modelInfo.modelHdr : NULL;
        if (!model || !model->meshHdrs || !pickupModel(obj->model->metadata.name.str))
            continue;
        float lo[3] = {32768,32768,32768}, hi[3] = {-32768,-32768,-32768};
        int valid = 1;
        for (int m = 0; m < model->meshCount && valid; ++m)
        {
            const s_MeshHeader* mesh = &model->meshHdrs[m];
            valid = mesh->verticesXy && mesh->verticesZ;
            for (int v = 0; valid && v < mesh->vertexCount; ++v)
            {
                float p[3] = {mesh->verticesXy[v].vx,mesh->verticesXy[v].vy,mesh->verticesZ[v]};
                for (int k = 0; k < 3; ++k)
                {
                    lo[k] = fminf(lo[k],p[k]);
                    hi[k] = fmaxf(hi[k],p[k]);
                }
            }
        }
        /* Alguns modelos (MAP_HIDE do hospital) têm a malha a metros da
         * origem; aí a origem é o ponto confiável e não desenhamos cópia. */
        if (!valid || hi[0] < lo[0] || hypotf(hypotf(lo[0]+hi[0],lo[1]+hi[1]),lo[2]+hi[2]) > 192.f)
            lo[0] = lo[1] = lo[2] = hi[0] = hi[1] = hi[2] = 0.f;
        Target* t = &s_objects[s_count++];
        SVECTOR rot = {Q10_TO_Q12(obj->rotationX),obj->rotationY,Q10_TO_Q12(obj->rotationZ)};
        memset(&t->world,0,sizeof(t->world));
        t->world.t[0] = obj->positionX;
        t->world.t[1] = obj->positionY;
        t->world.t[2] = obj->positionZ;
        Math_RotMatrixZxyNeg(&rot,&t->world);
        t->extent = 0.f;
        for (int k = 0; k < 3; ++k)
        {
            t->center[k] = (lo[k]+hi[k])*.5f;
            t->extent = fmaxf(t->extent,hi[k]-lo[k]);
        }
        t->pos = (Vec){t->world.t[0],t->world.t[1],t->world.t[2]};
        for (int k = 0; k < 3; ++k)
            t->pos = add(t->pos,mul((Vec){t->world.m[0][k],t->world.m[1][k],t->world.m[2][k]},t->center[k]/4096.f));
        memcpy(t->name,obj->model->metadata.name.str,8);
    }
}

static int matches(int id, const char name[8])
{
    switch (id)
    {
        case InvItemId_FirstAidKit:     return !memcmp(name,"AIDKIT_N",8);
        case InvItemId_HealthDrink:     return !memcmp(name,"DRINK_NE",8);
        case InvItemId_Ampoule:         return !memcmp(name,"AMPULE_N",8);
        case InvItemId_HandgunBullets:  return !memcmp(name,"BULLET_N",8);
        case InvItemId_RifleShells:     return !memcmp(name,"SHELL_NE",8);
        case InvItemId_ShotgunShells:   return !memcmp(name,"SHOT_NEA",8);
        case PC_GRIP_MAP:              return !memcmp(name,"MAP_HIDE",8) || !memcmp(name,"MAP_NEAR",8);
        default: return ((id >= InvItemId_LobbyKey && id <= InvItemId_KeyOfAratron) ||
                         id == InvItemId_SewerExitKey || id == InvItemId_SafeKey ||
                         id == InvItemId_KaufmannKey || id == InvItemId_MotorcycleKey) &&
                        (!memcmp(name,"KEY_HIDE",8) || !memcmp(name,"KEY_NEAR",8));
    }
}

void Pc_GripPickup(int id)
{
    s_pickup.id = 0;
    if (!g_PcConfig.naturalGrip || !g_SavegamePtr || s_map != g_SavegamePtr->mapIdx)
        return;
    const VECTOR3* p = &g_SysWork.playerWork.player.position;
    Vec root = {p->vx/16.f,p->vy/16.f,p->vz/16.f};
    float best = 1.25f*256.f;
    const Target* hit = NULL;
    for (int i = 0; i < s_count; ++i)
    {
        Vec delta = sub(s_objects[i].pos,root);
        float distance = hypotf(delta.x,delta.z);
        if (distance >= best || delta.y > 40.f || delta.y < -460.f || !matches(id,s_objects[i].name))
            continue;
        best = distance;
        hit = &s_objects[i];
    }
    SH_DBG("[GRIP] pickup item %d: %s", id, hit ? "reach" : "no visible model nearby");
    if (!hit)
    {
        for (int i = 0; i < s_count; ++i)
        {
            Vec delta = sub(s_objects[i].pos,root);
            SH_DBG("[GRIP]   %.8s at %.0f %.0f %.0f", s_objects[i].name, delta.x, delta.y, delta.z);
        }
        return;
    }
    s_pickup.world = hit->world;
    s_pickup.pos = hit->pos;
    memcpy(s_pickup.center,hit->center,sizeof(s_pickup.center));
    s_pickup.extent = hit->extent;
    s_pickup.id = id;
    s_pickup.map = s_map;
    s_pickup.time = s_pickup.wait = s_pickup.curl = 0.f;
    s_pickup.fade = 1.f;
    s_pickup.hand = s_pickup.grabbed = 0;
    strcpy(s_pickup.prop,"MAP_HIDE");
    if (id != PC_GRIP_MAP)
    {
        Fs_GetFileName(s_pickup.prop,Pc_ItemUnq_FromItemId(id));
        s_pickup.prop[5] = 0;
        if (id == InvItemId_LobbyKey)
            strcpy(s_pickup.prop,"UNQ40");
    }
}

static void reach(float dt, Vec forward, Vec right)
{
    Vec delta = sub(s_pickup.pos,pos(0));
    const char* stop = s_pickup.map != g_SavegamePtr->mapIdx ? "map" :
                       hypotf(delta.x,delta.z) > 340.f ? "far" :
                       dot(delta,forward) < -12.f ? "behind" :
                       g_SysWork.playerWork.extra.upperBodyState != PlayerUpperBodyState_None ? "upper body busy" :
                       s_pickup.time >= .86f ? "done" : NULL;
    if (stop)
    {
        SH_DBG("[GRIP] reach end (%s) t=%.2f", stop, s_pickup.time);
        s_pickup.id = 0;
        return;
    }
    if (!s_pickup.hand)
        s_pickup.hand = s_held == NO_VALUE ? HarryBone_RightHand : HarryBone_LeftHand;
    int hand = s_pickup.hand;
    /* O mapa de papel registra a coleta com a própria tela ainda aberta e
     * volta à exploração sob fade; o gesto espera a cena aparecer. */
    extern int g_PcMapScreenActive;
    if (s_pickup.time == 0.f && (g_PcMapScreenActive || !ScreenFade_IsNone()))
    {
        if ((s_pickup.wait += dt) > 3.f)
        {
            SH_DBG("[GRIP] reach end (fade) t=0.00");
            s_pickup.id = 0;
        }
        return;
    }
    if (s_pickup.time == 0.f)
        SH_DBG("[GRIP] reach start, hand %d, height %.0f", hand, -delta.y);
    float t = (s_pickup.time += dt);
    /* O jogo devolve o controle logo após o "Yes": se o jogador já anda,
     * a camada sai em vez de agachar por cima do passo. */
    if (g_SysWork.playerWork.extra.lowerBodyState != PlayerLowerBodyState_None)
        s_pickup.fade -= dt/.15f;
    if (s_pickup.fade <= 0.f)
    {
        SH_DBG("[GRIP] reach end (moving) t=%.2f", t);
        s_pickup.id = 0;
        return;
    }
    float w = smooth(t/.38f) * smooth((.86f-t)/.40f) * smooth(s_pickup.fade);
    float low = smooth((300.f+delta.y)/300.f);
    float lean = w*(.16f+.99f*low);
    Vec down = {0,1,0};
    Vec offset = sub(mul(down,158.f*low*w),mul(forward,45.f*low*w));
    Vec waist = pos(HarryBone_Torso);
    Vec pole = add(forward,mul(right,.32f));
    solve(HarryBone_LeftThigh,add(pos(HarryBone_LeftThigh),offset),pos(HarryBone_LeftFoot),
          sub(forward,mul(right,.32f)),w,0);
    solve(HarryBone_RightThigh,add(pos(HarryBone_RightThigh),offset),pos(HarryBone_RightFoot),pole,w,0);
    move(HarryBone_Hips,add(pos(HarryBone_Hips),offset));
    for (int i = HarryBone_Torso; i <= HarryBone_RightHand; ++i)
    {
        Vec p = rotate(sub(pos(i),waist),right,-lean);
        move(i,add(add(waist,offset),p));
        turn(i,right,-lean);
    }
    Vec shoulder = pos(hand-2);
    Vec dir = unit(sub(s_pickup.pos,shoulder));
    Vec wrist = sub(s_pickup.pos,mul(dir,21.f));
    Vec outside = mul(right,hand == HarryBone_LeftHand ? -1.f : 1.f);
    solve(hand-2,shoulder,wrist,add(down,outside),w,1);
    aim(hand,axis(hand,2),sub(s_pickup.pos,pos(hand)),.8f*w);
    aim(HarryBone_Head,axis(HarryBone_Head,2),sub(s_pickup.pos,pos(HarryBone_Head)),.54f*w);
    s_pickup.curl = smooth((t-.24f)/.14f)*smooth((.82f-t)/.14f);
}

static Vec transform(int i, Vec v)
{
    return add(pos(i),add(mul(axis(i,0),v.x),add(mul(axis(i,1),v.y),mul(axis(i,2),v.z))));
}

static void carry(float dt, Vec forward, Vec right)
{
    static int last = NO_VALUE, ammo;
    static float phase, kick, draw;
    static Vec support;
    int upper = g_SysWork.playerWork.extra.upperBodyState;
    int rounds = g_SysWork.playerCombat.currentWeaponAmmo;
    int changed = s_held != last;
    int longItem = s_held == InvItemId_HuntingRifle || s_held == InvItemId_Shotgun;
    int aiming = upper >= PlayerUpperBodyState_Aim && upper <= PlayerUpperBodyState_AimTargetLockSwitch;
    int idle = upper == PlayerUpperBodyState_None;
    if (changed)
    {
        s_support = kick = draw = 0.f;
        last = s_held;
    }
    if ((longItem || s_held == InvItemId_Handgun) && !changed && rounds < ammo && rounds >= 0 &&
        (aiming || upper == PlayerUpperBodyState_Attack))
        kick = 1.f;
    ammo = rounds;
    if (s_held == NO_VALUE || s_pickup.id || upper == PlayerUpperBodyState_Reload)
    {
        s_support = kick = 0.f;
        return;
    }
    phase = fmodf(phase+dt*1.65f,6.283185f);
    draw = fminf(1.f,draw+dt/.24f);
    kick = fmaxf(0.f,kick-dt/.18f);
    int hand = HarryBone_RightHand;
    if (longItem && aiming && !s_support)
    {
        /* O primeiro quadro de apoio já inclui a convenção de eixos da
         * animação equipada. Fixá-lo no referencial da direita evita que a
         * esquerda escorregue quando a camada visual desloca esse punho. */
        Vec v = sub(pos(HarryBone_LeftHand),pos(hand));
        support = (Vec){dot(v,axis(hand,0)),dot(v,axis(hand,1)),dot(v,axis(hand,2))};
    }
    s_support = fminf(1.f,fmaxf(0.f,s_support + (longItem && aiming ? dt : -dt)/.16f));
    float lift = idle ? 1.6f*sinf(phase) : 0.f;
    float recoil = kick*kick;
    float settle = idle ? 1.f-smooth(draw) : 0.f;
    Vec offset = add(mul(forward,-6.f*recoil-9.f*settle),(Vec){0,lift-4.f*recoil-12.f*settle,0});
    if (length(offset) > .1f)
    {
        solve(hand-2,pos(hand-2),add(pos(hand),offset),(Vec){0,0,0},1.f,1);
        turn(hand,right,.06f*recoil+.10f*settle);
    }
    if (s_support > 0.f)
    {
        int left = HarryBone_LeftHand;
        Vec delta = sub(transform(hand,support),pos(left));
        Vec target = add(pos(left),mul(delta,fminf(1.f,14.f/fmaxf(1.f,length(delta)))));
        solve(left-2,pos(left-2),target,(Vec){0,0,0},smooth(s_support),1);
    }
}

float Pc_GripCurl(int side, float fallback)
{
    if (!s_active)
        return fallback;
    if (s_pickup.id && (side ? HarryBone_RightHand : HarryBone_LeftHand) == s_pickup.hand)
        return .76f*s_pickup.curl;
    if (!side)
        return fallback+(.72f-fallback)*smooth(s_support);
    switch (s_held)
    {
        case InvItemId_Handgun:      return .89f;
        case InvItemId_KitchenKnife: return 1.f;
        case InvItemId_SteelPipe:    return .94f;
        case InvItemId_Shotgun:      return .83f;
        case InvItemId_HuntingRifle: return .86f;
        default:                     return fallback;
    }
}

int Pc_GripBone(int bone, MATRIX* world, MATRIX* view)
{
    if (!s_active || bone < 0 || bone >= HarryBone_Count)
        return 0;
    GsCOORDINATE2 coord = {0};
    coord.coord = s_pose[bone];
    Vw_CoordToWorldAndViewMatrices(&coord,world,view);
    return 1;
}

static void prop(int bone, const char* name, const float center[3], float extent)
{
    MATRIX world, view;
    if (Pc_GripBone(bone,&world,&view))
        Pc_WorldMesh_ItemEmit(name,&view,&world,center,extent,1);
}

/* Até a mão chegar, o item fica onde o jogo o desenhava (a flag de
 * coleta já o tirou do chão atrás da tela de "Yes/No"). Na pegada, ele
 * mantém a orientação que tinha e passa a seguir a palma até ir para o
 * bolso. */
static void pickupProp(void)
{
    MATRIX m = s_pickup.world, world, view;
    int hand = s_pickup.hand;
    if (s_pickup.time >= .37f && hand)
    {
        float r[3][3];
        if (!s_pickup.grabbed)
        {
            for (int a = 0; a < 3; ++a)
                for (int b = 0; b < 3; ++b)
                {
                    float v = 0.f;
                    for (int k = 0; k < 3; ++k)
                        v += s_pose[hand].m[k][a]*(float)s_pickup.world.m[k][b];
                    s_pickup.rel[a][b] = v/(4096.f*4096.f);
                }
            s_pickup.grabbed = 1;
        }
        for (int a = 0; a < 3; ++a)
            for (int b = 0; b < 3; ++b)
            {
                float v = 0.f;
                for (int k = 0; k < 3; ++k)
                    v += s_pose[hand].m[a][k]/4096.f*s_pickup.rel[k][b];
                r[a][b] = v;
                m.m[a][b] = lroundf(v*4096.f);
            }
        Vec palm = transform(hand,(Vec){0.f,-2.4f,22.f});
        float blend = smooth((s_pickup.time-.37f)/.10f);
        for (int a = 0; a < 3; ++a)
        {
            float held = (&palm.x)[a];
            for (int k = 0; k < 3; ++k)
                held -= r[a][k]*s_pickup.center[k];
            m.t[a] = lroundf(s_pickup.world.t[a]+(held-s_pickup.world.t[a])*blend);
        }
    }
    if (s_pickup.extent <= 0.f)
        return;
    GsCOORDINATE2 coord = {0};
    coord.coord = m;
    Vw_CoordToWorldAndViewMatrices(&coord,&world,&view);
    Pc_WorldMesh_ItemEmit(s_pickup.prop,&view,&world,s_pickup.center,s_pickup.extent,s_pickup.grabbed);
}

static void accessories(float dt)
{
    static float swing, phase;
    extern int g_PcFpsCam;
    if (!g_PcConfig.worldItems || !g_PcConfig.allowLooseFiles)
        return;
    if (s_pickup.id && s_pickup.time < .69f)
        pickupProp();
    if (g_PcFpsCam)
        return;
    int walking = g_SysWork.playerWork.extra.lowerBodyState != PlayerLowerBodyState_None;
    swing += ((walking ? 1.f : 0.f)-swing)*fminf(1.f,dt*8.f);
    phase = fmodf(phase+dt*8.f,6.283185f);
    for (int i = 0; i < INV_ITEM_COUNT_MAX; ++i)
    {
        int id = g_SavegamePtr->items[i].id_0;
        if (id == InvItemId_Flashlight && g_SysWork.lightBoneCoord == &g_SysWork.playerBoneCoords[HarryBone_Torso])
        {
            s32 off[3] = {0};
            Pc_SkinChara_HeroLightOffset(off);
            const VECTOR3* p = &g_SysWork.lightPosition;
            float center[3] = {(p->vx+off[0])/16.f,(p->vy+off[1])/16.f,(p->vz+off[2])/16.f};
            prop(HarryBone_Torso,"UNQE0",center,29.f);
        }
        else if (id == InvItemId_PocketRadio)
            /* No bolso da frente do casaco, meio enterrado: ao lado do quadril ele
             * saía da silhueta e parecia flutuar. */
            prop(HarryBone_Hips,"UNQE1",(float[3]){24,28,20+1.5f*swing*sinf(phase)},33.f);
    }
}

void Pc_GripBegin(const GsCOORDINATE2* coords)
{
    s_active = 0;
    if (!g_PcConfig.naturalGrip || coords != g_SysWork.playerBoneCoords || !g_SavegamePtr ||
        g_GameWork.gameState != GameState_InGame || g_SysWork.sysState != SysState_Gameplay ||
        (g_SysWork.sysFlags & SysFlag_CutsceneActive) || g_SysWork.playerWork.player.health <= 0)
        return;
    float dt = fminf(.08f,fmaxf(0.f,g_DeltaTime/4096.f));
    s_active = 1;
    for (int i = 0; i < HarryBone_Count; ++i)
        Vw_CoordHierarchyMatrixCompute(&g_SysWork.playerBoneCoords[i],&s_pose[i]);
    s_held = g_WorldGfxWork.heldItem.bone.modelInfo.field_0 >= 0 ? g_WorldGfxWork.heldItem.itemId : NO_VALUE;
    Vec forward = axis(0,2), right = axis(0,0);
    if (s_pickup.id)
        reach(dt,forward,right);
    carry(dt,forward,right);
    accessories(dt);
}

void Pc_GripEnd(void)
{
    s_active = 0;
}
