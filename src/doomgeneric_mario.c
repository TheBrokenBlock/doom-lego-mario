// doomgeneric_mario.c — doomgeneric platform layer for the LEGO Super Mario
// figure (sets 71360 / 71387 / 71403 share the same electronics).
//
// This is a SKELETON. Every function that touches real hardware calls a
// hal_*() function that does not exist yet — those are the TODOs that get
// filled in once Cayden has opened a figure, identified the SoC and LCD
// controller, and got a debug connection (see ../PLAN.md). The Doom-side
// logic in this file — especially the input scheme — is complete and is
// meant to be compiled and exercised on a host first (see src/README.md).
//
// Build with the vendored core in ./doomgeneric, e.g.:
//   -DDOOMGENERIC_RESX=160 -DDOOMGENERIC_RESY=100 -DCMAP256
// CMAP256 makes pixel_t a palette index (1 byte/px) instead of 32-bit
// XRGB — on a microcontroller-class target that is the difference between
// a 25 KB and a 100 KB framebuffer at 160x100. Internal render resolution
// is a guess until the panel is measured; Doom is perfectly happy at
// 160x100 (it shipped at 320x200 and scales down gracefully).
//
// ---------------------------------------------------------------------------
// CONTROL SCHEME — designed by Muse, delegated by Cayden (2026-12-07)
// ---------------------------------------------------------------------------
// First, what the figure ACTUALLY has (from the teardown / BLE research in
// ../RESEARCH.md — do not invent inputs that are not on the toy):
//
//   EXISTS:
//     * 3-axis accelerometer (tilt, shake, hop, stomp — the stock firmware
//       already recognises jump / shake / fall gestures from it)
//     * Colour + barcode sensor in the feet (solid colours, and the printed
//       5-line barcode tiles, 210 codes, values 0x01..0xD2)
//     * Pants sensor (6-bit mechanical code for which pants are fitted)
//     * Exactly TWO physical buttons, both on the back: POWER and BLUETOOTH
//     * Speaker, one big custom LCD behind the face + belly windows
//
//   DOES NOT EXIST (flagged because everyone assumes at least one of these):
//     * No D-pad, joystick, trigger or shoulder buttons of any kind
//     * No touchscreen
//     * The hat is NOT a button. "Press Mario's hat" interactions in the
//       stock toy are the accelerometer noticing a tap, not a switch.
//     * No analogue input of any kind — tilt is the only "stick" we get.
//
// So the scheme leans on the two things the figure is genuinely good at:
// continuous tilt for movement, and big whole-body gestures for actions.
// It is deliberately the James Brown LEGO-brick-Doom philosophy (tilt +
// tap, see RESEARCH.md) scaled up to a figure you hold in two hands:
//
//   MOVEMENT (continuous, from the accelerometer, with deadzone+hysteresis)
//     Tilt forward ................ KEY_UPARROW    (walk forward, held)
//     Tilt forward HARD ........... + KEY_RSHIFT   (lean = run)
//     Tilt backward ............... KEY_DOWNARROW  (backpedal, held)
//     Roll left / right ........... KEY_LEFTARROW / KEY_RIGHTARROW (turn)
//     Roll HARD left / right ...... KEY_STRAFE_L / KEY_STRAFE_R
//                                   (past ~35 deg a turn becomes a strafe:
//                                    dodging sideways matters more than
//                                    spinning once you're leaning that far)
//
//   ACTIONS (discrete gestures, edge-triggered)
//     STOMP — sharp downward jolt (pat him down hard / bounce him on the
//       table, Z-axis spike). This is FIRE (KEY_FIRE). One stomp = one
//       shot; keep bouncing and the shot repeats, and if stomps keep
//       landing inside the retrigger window the fire key stays HELD, so
//       the chaingun still works — it just feels like a jackhammer.
//       Rationale: stomping is the most Mario gesture there is (it's how
//       he kills Goombas), it's unmistakable to the sensor, and it can't
//       be confused with any tilt state.
//     HOP — lift the figure up sharply (stock "jump" gesture, upward
//       accel + brief weightlessness). This is USE (KEY_USE): open
//       doors, flip switches, talk to walls. Mario jumps, Doomguy uses.
//     SHAKE — vigorous side-to-side shake (stock shake gesture).
//       Cycles to the next weapon (sends the next weapon number key).
//       You're shaking a different gun out of him. Obviously.
//     FLIP — hold him upside down for ~1 s. ESCAPE (menu / pause).
//       Deliberate, impossible to do by accident mid-fight, and funny.
//
//   BUTTONS (the only two, both on his back — reachable by a thumb while
//   holding him, which is exactly how you hold him to tilt him anyway)
//     BLUETOOTH short press ....... KEY_ENTER  (menu confirm / start)
//     BLUETOOTH long press (>800ms) KEY_TAB    (automap — "phone a friend")
//     POWER ........................ NOT mapped in gameplay. It is the
//       power switch; in custom firmware we own it, but a control scheme
//       that can turn the toy off mid-demon is a bad scheme. Power stays
//       power.
//
//   COLOUR / BARCODE SENSOR (optional layer — game is fully playable
//   without any tiles; this is the LEGO-native garnish)
//     Printed barcode tiles = weapon hot-select. Print a strip of tiles
//       (codes per bricklife/LEGO-Mario-Reveng), stand him on one, get
//       that gun: tile -> '2' pistol ... '7' BFG. Your physical LEGO
//       course becomes the weapon wheel.
//     Solid colours in menus only: green tile = ENTER (go),
//       red tile = ESCAPE (stop). Disabled during gameplay so walking
//       over a coloured brick never fires a menu key by accident.
//
//   PANTS SENSOR (spare input, currently a gag — wired as a TODO)
//     Pants code is read once at boot: in the menu it could pick the
//       skill level (stock pants = "Hurt Me Plenty", Fire pants =
//       "Ultra-Violence"...). Not implemented; see mario_boot_pants_skill().
//
// Every threshold below is a #define so it can be tuned on the bench with
// a real figure in hand. All of them WILL need tuning. Budget an evening.
// ---------------------------------------------------------------------------

#include <stdint.h>
#include <string.h>

#include "doomgeneric.h"
#include "doomkeys.h"

//===----------------------------------------------------------------------===
// HAL — implement these against the real board (ALL TODO)
//===----------------------------------------------------------------------===
// TODO(hardware): one-time board bring-up — clocks, LCD power/reset,
// sensor power. Called once from DG_Init.
extern void hal_board_init(void);

// TODO(hardware): initialise the LCD and return its real geometry.
// The panel is ONE custom LCD behind the eyes/mouth/belly windows; its
// resolution and controller are unknown until the board is reversed.
// Fill in *out_w/*out_h with the FULL panel size, not just the belly area.
extern void hal_lcd_init(int *out_w, int *out_h);

// TODO(hardware): push an RGB565 rectangle to the panel at (x, y).
// The belly window is a sub-rectangle of the panel; DG_DrawFrame computes
// where. If the controller wants a different pixel format, convert here
// or in DG_DrawFrame — this signature is the contract, keep it.
extern void hal_lcd_blit_rgb565(int x, int y, int w, int h,
                                const uint16_t *pixels);

// TODO(hardware): set backlight brightness 0..255 (255 = stock).
extern void hal_lcd_backlight(uint8_t level);

// TODO(hardware): read the 3-axis accelerometer, units of milli-g,
// x = right, y = forward (away from player, over Mario's nose),
// z = up (so ~+1000 on z when he's standing still on a table).
// Return 0 on success. Sample rate >= 50 Hz or gestures get mushy.
extern int hal_accel_read(int16_t *x, int16_t *y, int16_t *z);

// TODO(hardware): button states, 1 = currently held.
// BTN_BLUETOOTH is the back Bluetooth button. There is deliberately no
// BTN_POWER here: power is not a game input (see scheme notes above).
#define MARIO_BTN_BLUETOOTH 0
extern int hal_button_read(int button);

// TODO(hardware): last thing the foot sensor saw. Colour is the stock
// sensor's colour index (or -1 for none); barcode is 0x01..0xD2 for a
// printed barcode tile, or 0 for "not a barcode". Poll, don't block.
extern void hal_foot_sensor_read(int *colour, int *barcode);

// TODO(hardware): monotonic millisecond tick (any free-running timer).
extern uint32_t hal_ticks_ms(void);

// TODO(hardware): sleep / busy-wait for ms milliseconds.
extern void hal_sleep_ms(uint32_t ms);

// TODO(hardware): 6-bit pants code (0 = no pants sensed).
extern int hal_pants_read(void);

// TODO(sound): the figure has a speaker and (probably) a small amp, but
// doomgeneric ships silent unless FEATURE_SOUND is defined and a
// DG_sound_module / DG_music_module is provided. Sound is a stretch
// goal — Doom with no sound is still Doom; Doom with no picture is not.
// When attempted, start with SFX only (OPL music is its own project).

//===----------------------------------------------------------------------===
// Configuration
//===----------------------------------------------------------------------===
// Where on the panel the belly window sits, in panel pixels.
// TODO(hardware): measure on the real panel. These are placeholders —
// the belly window is roughly centred, roughly 1x2-plate sized.
#define MARIO_BELLY_X 60
#define MARIO_BELLY_Y 150
#define MARIO_BELLY_W 120
#define MARIO_BELLY_H 100

// Tilt thresholds (milli-g on the relevant axis), with hysteresis so a
// key doesn't chatter on the boundary. Tune on the bench.
#define TILT_DEADZONE_MG     180   // below this: "level", no movement key
#define TILT_RELEASE_MG      120   // release threshold (hysteresis)
#define TILT_RUN_MG          650   // pitch past this also holds "run"
#define TURN_MIN_DEG_MG      200   // roll that starts a turn  (~12 deg)
#define STRAFE_MIN_MG        600   // roll past this strafes instead (~37 deg)

// Gesture thresholds.
#define STOMP_SPIKE_MG       2400  // downward z spike = fire
#define HOP_SPIKE_MG         2200  // upward z spike...
#define HOP_FREEFALL_MG      350   // ...followed by near-weightlessness = use
#define SHAKE_AXIS_MG        1500  // lateral accel for a shake half-cycle
#define SHAKE_HALF_CYCLES    4     // back-and-forths that count as a shake
#define SHAKE_WINDOW_MS      700
#define FLIP_Z_MG            (-700) // z below this = he's upside down
#define FLIP_HOLD_MS         1000  // held that long = menu/pause
#define FIRE_RETRIGGER_MS    250   // stomps closer than this keep FIRE held
#define BTN_LONG_PRESS_MS    800   // Bluetooth long press = automap

//===----------------------------------------------------------------------===
// Key event queue — doomgeneric polls DG_GetKey() for one event at a time,
// but our inputs are continuous states and gestures. So: a poll function
// runs the state machines and pushes press/release events into this ring
// buffer; DG_GetKey() just drains it.
//===----------------------------------------------------------------------===
#define KEYQ_SIZE 32
static uint8_t keyq_key[KEYQ_SIZE];
static uint8_t keyq_pressed[KEYQ_SIZE];
static int keyq_head, keyq_tail;

static void keyq_push(int pressed, unsigned char key) {
    int next = (keyq_tail + 1) % KEYQ_SIZE;
    if (next == keyq_head) return;  // full: drop (input lag is worse)
    keyq_key[keyq_tail] = key;
    keyq_pressed[keyq_tail] = (uint8_t)pressed;
    keyq_tail = next;
}

// Tracks one continuous (held) virtual key with hysteresis.
typedef struct {
    unsigned char key;
    int down;
} held_key_t;

static void held_key_update(held_key_t *hk, int engage, int release) {
    if (engage && !hk->down) {
        hk->down = 1;
        keyq_push(1, hk->key);
    } else if (release && hk->down) {
        hk->down = 0;
        keyq_push(0, hk->key);
    }
}

//===----------------------------------------------------------------------===
// Input state machines
//===----------------------------------------------------------------------===
static held_key_t hk_forward = { KEY_UPARROW, 0 };
static held_key_t hk_back    = { KEY_DOWNARROW, 0 };
static held_key_t hk_run     = { KEY_RSHIFT, 0 };
static held_key_t hk_left    = { KEY_LEFTARROW, 0 };
static held_key_t hk_right   = { KEY_RIGHTARROW, 0 };
static held_key_t hk_strafe_l = { KEY_STRAFE_L, 0 };
static held_key_t hk_strafe_r = { KEY_STRAFE_R, 0 };
static held_key_t hk_fire    = { KEY_FIRE, 0 };

static uint32_t last_stomp_ms;      // for FIRE retrigger/hold
static uint32_t flip_since_ms;      // 0 = not currently flipped
static int      shake_half_cycles;
static uint32_t shake_window_start_ms;
static int      shake_last_sign;
static uint32_t hop_arm_ms;         // upward spike seen, awaiting freefall
static uint32_t btn_bt_down_ms;     // 0 = Bluetooth button up
static int      btn_bt_long_sent;
static int      current_weapon = 2; // for shake-to-cycle (2..7)
static int      in_menu_hint;       // set by DG_SetWindowTitle hook below

// Weapon-select barcodes: tile code -> Doom weapon number key.
// TODO(content): pick real barcode values from the printed-tile table in
// bricklife/LEGO-Mario-Reveng (IOType-0x49.md) when printing the strip;
// these slots are placeholders for "the seven tiles we printed".
static const struct { int barcode; unsigned char key; } weapon_tiles[] = {
    { 0x10, '2' },  // pistol
    { 0x11, '3' },  // shotgun
    { 0x12, '4' },  // chaingun
    { 0x13, '5' },  // rocket launcher
    { 0x14, '6' },  // plasma gun
    { 0x15, '7' },  // BFG
    { 0, 0 }
};

static void tap_key(unsigned char key) {
    keyq_push(1, key);
    keyq_push(0, key);
}

// Called every tick (from DG_GetKey, and once per frame from DG_DrawFrame
// is also fine). Reads sensors, updates all state machines.
static void mario_input_poll(void) {
    int16_t ax = 0, ay = 0, az = 0;
    uint32_t now = hal_ticks_ms();
    if (hal_accel_read(&ax, &ay, &az) != 0) return;

    //--- Continuous tilt -> movement keys -------------------------------
    // Forward/back: pitch (y axis). Note sign: nose-down = forward.
    held_key_update(&hk_forward,
                    ay > TILT_DEADZONE_MG, ay < TILT_RELEASE_MG);
    held_key_update(&hk_back,
                    ay < -TILT_DEADZONE_MG, ay > -TILT_RELEASE_MG);
    held_key_update(&hk_run,
                    ay > TILT_RUN_MG, ay < TILT_RUN_MG - 100);

    // Turn vs strafe on roll (x axis): gentle roll turns, hard roll strafes.
    int roll = ax;
    held_key_update(&hk_left,
                    roll < -TURN_MIN_DEG_MG && roll > -STRAFE_MIN_MG,
                    roll > -TURN_MIN_DEG_MG + 60 || roll <= -STRAFE_MIN_MG);
    held_key_update(&hk_right,
                    roll > TURN_MIN_DEG_MG && roll < STRAFE_MIN_MG,
                    roll < TURN_MIN_DEG_MG - 60 || roll >= STRAFE_MIN_MG);
    held_key_update(&hk_strafe_l, roll <= -STRAFE_MIN_MG,
                    roll > -STRAFE_MIN_MG + 60);
    held_key_update(&hk_strafe_r, roll >= STRAFE_MIN_MG,
                    roll < STRAFE_MIN_MG - 60);

    //--- STOMP = fire ----------------------------------------------------
    // A stomp is a sharp downward jolt: total accel magnitude spikes as he
    // hits the table. Using magnitude (not just z) makes it work even if
    // he's tilted when stomped.
    int32_t mag = ax; if (mag < 0) mag = -mag;
    { int32_t m = ay; if (m < 0) m = -m; if (m > mag) mag = m; }
    { int32_t m = az; if (m < 0) m = -m; if (m > mag) mag = m; }
    if (mag > STOMP_SPIKE_MG) last_stomp_ms = now;
    // FIRE is held while stomps keep landing inside the retrigger window.
    held_key_update(&hk_fire,
                    (now - last_stomp_ms) < FIRE_RETRIGGER_MS && last_stomp_ms != 0,
                    (now - last_stomp_ms) >= FIRE_RETRIGGER_MS);

    //--- HOP = use -------------------------------------------------------
    // Upward spike, then brief near-freefall as he leaves your hand/table.
    if (mag > HOP_SPIKE_MG && az > 0) hop_arm_ms = now;
    if (hop_arm_ms && (now - hop_arm_ms) < 200 && az < HOP_FREEFALL_MG) {
        tap_key(KEY_USE);
        hop_arm_ms = 0;
    } else if (hop_arm_ms && (now - hop_arm_ms) >= 200) {
        hop_arm_ms = 0;
    }

    //--- SHAKE = next weapon ----------------------------------------------
    int sign = (ax > SHAKE_AXIS_MG) ? 1 : (ax < -SHAKE_AXIS_MG) ? -1 : 0;
    if (sign != 0 && shake_last_sign != 0 && sign != shake_last_sign) {
        if (now - shake_window_start_ms > SHAKE_WINDOW_MS) {
            shake_half_cycles = 0;
            shake_window_start_ms = now;
        }
        if (++shake_half_cycles >= SHAKE_HALF_CYCLES) {
            shake_half_cycles = 0;
            if (++current_weapon > 7) current_weapon = 2;
            tap_key((unsigned char)('0' + current_weapon));
        }
    }
    if (sign != 0) shake_last_sign = sign;

    //--- FLIP (held upside down) = menu/pause ------------------------------
    if (az < FLIP_Z_MG) {
        if (flip_since_ms == 0) flip_since_ms = now;
        else if (now - flip_since_ms > FLIP_HOLD_MS) {
            tap_key(KEY_ESCAPE);
            flip_since_ms = now + FLIP_HOLD_MS;  // don't re-fire instantly
        }
    } else {
        flip_since_ms = 0;
    }

    //--- Bluetooth button: short = ENTER, long = TAB (automap) -------------
    if (hal_button_read(MARIO_BTN_BLUETOOTH)) {
        if (btn_bt_down_ms == 0) {
            btn_bt_down_ms = now;
            btn_bt_long_sent = 0;
        } else if (!btn_bt_long_sent && now - btn_bt_down_ms > BTN_LONG_PRESS_MS) {
            tap_key(KEY_TAB);
            btn_bt_long_sent = 1;
        }
    } else if (btn_bt_down_ms != 0) {
        if (!btn_bt_long_sent) tap_key(KEY_ENTER);
        btn_bt_down_ms = 0;
    }

    //--- Foot sensor: barcode weapon select; menu colours ------------------
    int colour = -1, barcode = 0;
    hal_foot_sensor_read(&colour, &barcode);
    static int last_barcode;
    if (barcode != 0 && barcode != last_barcode) {
        for (int i = 0; weapon_tiles[i].barcode; i++) {
            if (weapon_tiles[i].barcode == barcode) {
                current_weapon = weapon_tiles[i].key - '0';
                tap_key(weapon_tiles[i].key);
            }
        }
    }
    last_barcode = barcode;

    // TODO(input): solid-colour menu shortcuts (green = ENTER, red =
    // ESCAPE) — only safe once we can reliably tell "in a menu" from "in
    // the game". in_menu_hint (set from DG_SetWindowTitle) is the hook;
    // Doom's title callback is not a reliable menu signal, so this stays
    // off until we add a real game-state check (gamestate == GS_LEVEL).
    (void)colour; (void)in_menu_hint;
}

// TODO(input): pants-based skill select. Read hal_pants_read() once in
// DG_Init; if we ever wire this up, the mapping is: no/standard pants =
// leave the menu alone, and let Cayden pick like a civilised person.
// (The gag version — Fire pants = Ultra-Violence — is in PLAN.md.)

//===----------------------------------------------------------------------===
// doomgeneric platform functions
//===----------------------------------------------------------------------===
static int lcd_w, lcd_h;
static uint16_t blit_buf[MARIO_BELLY_W * MARIO_BELLY_H];

void DG_Init(void) {
    hal_board_init();                    // TODO(hardware)
    hal_lcd_init(&lcd_w, &lcd_h);        // TODO(hardware)
    hal_lcd_backlight(255);              // TODO(hardware)
    // TODO(memory): doomgeneric mallocs its framebuffer and the engine
    // zone-allocs several MB on a stock build. On the figure this needs
    // the static-arena allocator described in PLAN.md — the engine must
    // be built with the reduced zone size and CMAP256 (see file header).
}

void DG_DrawFrame(void) {
    // DG_ScreenBuffer is DOOMGENERIC_RESX x DOOMGENERIC_RESY pixels of
    // pixel_t (palette indices with CMAP256, else 32-bit XRGB).
    // Scale/crop it into the belly window and convert to RGB565.
    //
    // NOTE: Doom renders the status bar at the bottom of its frame; a
    // straight scale of the whole frame into the belly window keeps the
    // HUD readable-ish. If the belly window turns out too small, the
    // fallback is cropping the centre of the 3D view and drawing the HUD
    // on the EYES region of the panel instead (the panel is one piece of
    // glass — the eyes are just more pixels we own). TODO(hardware).
#ifdef CMAP256
    // TODO(video): palette lookup — doomgeneric exposes the palette via
    // the engine's W_GetPalette / I_SetPalette path; cache the 256-entry
    // RGB565 table when the palette changes instead of converting here.
    extern const uint16_t *mario_palette_rgb565(void);  // TODO(video)
    const uint16_t *pal = mario_palette_rgb565();
    const uint8_t *src = (const uint8_t *)DG_ScreenBuffer;
    for (int y = 0; y < MARIO_BELLY_H; y++) {
        int sy = y * DOOMGENERIC_RESY / MARIO_BELLY_H;
        for (int x = 0; x < MARIO_BELLY_W; x++) {
            int sx = x * DOOMGENERIC_RESX / MARIO_BELLY_W;
            blit_buf[y * MARIO_BELLY_W + x] = pal[src[sy * DOOMGENERIC_RESX + sx]];
        }
    }
#else
    const uint32_t *src = (const uint32_t *)DG_ScreenBuffer;
    for (int y = 0; y < MARIO_BELLY_H; y++) {
        int sy = y * DOOMGENERIC_RESY / MARIO_BELLY_H;
        for (int x = 0; x < MARIO_BELLY_W; x++) {
            int sx = x * DOOMGENERIC_RESX / MARIO_BELLY_W;
            uint32_t p = src[sy * DOOMGENERIC_RESX + sx];
            blit_buf[y * MARIO_BELLY_W + x] =
                (uint16_t)(((p >> 8) & 0xF800) | ((p >> 5) & 0x07E0) |
                           ((p >> 3) & 0x001F));
        }
    }
#endif
    hal_lcd_blit_rgb565(MARIO_BELLY_X, MARIO_BELLY_Y,
                        MARIO_BELLY_W, MARIO_BELLY_H, blit_buf);  // TODO(hardware)

    mario_input_poll();  // keep input latency under one frame
}

void DG_SleepMs(uint32_t ms) {
    hal_sleep_ms(ms);  // TODO(hardware)
}

uint32_t DG_GetTicksMs(void) {
    return hal_ticks_ms();  // TODO(hardware)
}

int DG_GetKey(int *pressed, unsigned char *key) {
    mario_input_poll();
    if (keyq_head == keyq_tail) return 0;
    *pressed = keyq_pressed[keyq_head];
    *key = keyq_key[keyq_head];
    keyq_head = (keyq_head + 1) % KEYQ_SIZE;
    return 1;
}

void DG_SetWindowTitle(const char *title) {
    // No window, no title. One day: draw the level name across the eyes.
    (void)title;
    in_menu_hint = 0;
}

//===----------------------------------------------------------------------===
// Entry point + WAD notes
//===----------------------------------------------------------------------===
// TODO(wad): the engine opens the IWAD with stdio (fopen/fread/fseek).
// On the figure there is no filesystem until we build one. Options, in
// order of preference (see PLAN.md "The WAD problem"):
//   1. WAD lives in external SPI flash, memory-mapped (XIP): retarget
//      the stdio calls in w_file.c / m_misc.c to a tiny read-only
//      "filesystem" over the flash window. Cleanest if the flash is big
//      enough for a minimised WAD (~250 KB "Minimal DOOM" style, or a
//      WHX-compressed shareware WAD à la rp2040-doom at ~1.6 MB).
//   2. WAD linked into the firmware image as a byte array (incbin) with
//      the same stdio shim serving from RAM/flash. Works only for the
//      smallest minimised WADs.
//   3. Stream the WAD over BLE from a phone. Funny demo, bad game.
// The argv below assumes option 1/2 with the shim resolving "doom1.wad".

static char *mario_argv[] = { "doom", "-iwad", "doom1.wad", NULL };

void mario_main(void) {
    doomgeneric_Create(3, mario_argv);
    for (;;) {
        doomgeneric_Tick();
    }
}
