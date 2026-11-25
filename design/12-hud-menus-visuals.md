# Mortui — 12 · HUD, Menus & Visuals

> Covers everything the player **sees**, apart from the rules themselves. Split in 4 parts, done in order:
> **A · Foundations** (perspective, resolution, drawing style, palette, color language, lighting, fonts) → **B · Look sheet** (what every thing looks like) → **C · HUD & in-match UI** → **D · Menus, game flow, save file & game feel**.
> Visual numbers (glow sizes, flicker timing, shake strength…) are **balance values** in `balance.py` → `VISUALS` section. *(default)* = small detail filled in for completeness; change freely.

---

## Part A · Foundations

### A1. Perspective
- **True top-down**: seen from straight above. Characters and creatures rotate freely to face their target, which only works from straight above (a 3/4 sprite turned 90° looks wrong).
- Walls are seen from above too: a dark band, no front faces.

### A2. Resolution
- **Internal surface: 1280 × 720**, scaled to the window / fullscreen with black bars (`01-player-core.md` §9).
- **1 tile = 20 px.** The player (~2 tiles) is ~40 px wide.
- The `px` values in `08-power-tasks.md` are pixels of this surface.

### A3. Drawing style
- **Two-tone shaded + thin outline** (option B of the style test): every shape has a darker base and a lighter top part, lit from the **top-left**, with a thin dark outline (~1 px at 1280 × 720).
- **Drop shadows** under creatures, the player, props, stations and machines: a soft dark copy of the shape, offset down-right.
- SVGs use only plain shapes, fills, strokes and gradients. **No filters, blur, masks, clip paths or text** inside SVGs (pygame-ce's SVG loader doesn't support them). Glows and effects are drawn in code.

### A4. Palette
- **Mansion:** warm faded luxury, fairly rich but not too vivid (palette option 2, "Sickly Contrast" mansion).
- **Creatures:** warm, dusty, faded colors that belong to the house (olive, brown, ivory bone), from palette option 1 ("Faded Luxury"). They stand out by their **outline, shading and drop shadow**, not by contrasting hues. To check in the crowd test: if a creature gets lost on the carpet, raise its brightness a little, don't change its hue.
- **One mansion palette** for all rooms, each room with only a **small tint** (tints → Part B, with the props).
- **The main carpet is red.** So red is never the main danger signal (§A5).
- **Creatures never use bright purple** (reserved for enemy shots, §A5) or cyan (Energy Shield). Only exception: the Bats' **muted, dark plum** (dusty, never glowing), so it can't be mistaken for a shot.

Base colors (starting values, tweak freely; the full list per thing → Part B):

| Use | Color | | Use | Color |
|---|---|---|---|---|
| Wood floor | `#5c3a24` | | Zombie skin | `#a39a6a` |
| Wood (furniture) | `#6e4529` | | Zombie clothes | `#6b5a40` |
| Red carpet | `#82222f` | | Spider | `#3e2c26` |
| Gold trim / brass | `#c39a4c` | | Bone (skeletons) | `#d9ccb0` |
| Wall top | `#35262a` | | Creature eyes | `#d8313b` |
| Black lacquer (piano) | `#251f22` | | Player coat | `#2e3a5c` |
| Station / machine body | `#5b3524` | | Outline | `#1b1216` |

### A5. Color language
One meaning per color across the whole game. Important signals never rely on color alone (shape, flash or icon too, like `08-power-tasks.md` §1).

| Meaning | Color |
|---|---|
| Your shots | **White-gold** |
| Enemy shots & splash | **Purple** (so creatures themselves avoid purple) |
| Attack wind-up (danger) | **White flash + orange** |
| Can interact / buy | **Gold** glow |
| Coins, lucky kills | **Gold** |
| Health | **Red** |
| Armor / defense | **Steel gray** |
| Energy Shield (creature + perk) | **Cyan** |
| Poison | **Toxic green** |
| Slow (Slow Bullets, webs) | **Frost white** |
| Power / electricity | **Amber** |
| Locked / unavailable | **Gray** |
| Can't afford / coin loss | **Red** |

### A6. Lighting
- **Overall dim** mansion, in both power states.
- **Power off vs on: small difference.** Off is a little darker and cooler; on is a little brighter and warmer (about 80% vs 100%, tune in testing).
- **Light sources:** chandeliers, lamps and candles drawn as soft glows. Their positions are `light` objects in the map, placed in the map editor (a script proposes them per room; the user checks them). Power on lights them up, so "on" is visible even with a small brightness change.
- **Power-on moment:** the lights **flicker on** over about 1.5 s (`POWER_ON_FLICKER_TIME`), with a sound.
- **Garden:** outdoors, **moonlight blue**, not affected by the power.
- **Light from effects:** muzzle flashes, explosions and the Ray Gun briefly light up their surroundings (additive glow images).
- **Vignette:** slightly darker screen edges, always on.
- **No real-time shadows.** Only the drop shadows of §A3.
- **Translucent Spider:** hard to see with or without power (`03-enemies.md` §2).

### A7. What you can see (room visibility)
Rooms are separated by empty space (outside), but some are close: from the top of the Ballroom the Garden (~12 tiles away) would be on screen. So visibility is **room-based**:
- **Visible:** the room you're in, plus every room connected to it through an **open** door or gate. Drawn normally, with their creatures.
- **Locked rooms** connected to your room by a closed door: **very dark**, furniture faintly visible (a tease), no creatures shown. Clear once the door opens.
- **Everything else** (other rooms, the empty space `.` between rooms): **dark**. Creatures there are not drawn.
- **Changing rooms:** a room that becomes visible fades in quickly (`ROOM_FADE_TIME` ~0.25 s *(default)*); one that stops being visible fades out the same way.
- "The room you're in" = the room of the tile under the player's center. Doorways count as both rooms *(default)*, so standing in a door shows both sides. Door and gate tiles are wall tiles in the map file, so the game uses `MapData.rooms_at()`, which returns both rooms for a tile inside a door or gate.
- **Map icons follow this too:** an object only counts as **seen** (minimap / Tab icon, `02-map-and-rooms.md` §8) when it is on screen **and** in a visible room. Dark rooms never reveal icons.
- No line of sight inside a room: furniture never hides creatures.
- **Cheap to draw:** the darkness is pre-made per room (one mask per room, built at load), so each frame just blends a few masks.
- The **Tab map and minimap** are not affected (they follow `02-map-and-rooms.md` §8).

### A8. Fonts
Three roles, the "Old case file" set. All free to ship with the game (Google Fonts), included as TTF files in `assets/fonts/`.

| Role | Font | License | Used for |
|---|---|---|---|
| **Title** | **IM Fell English SC** | OFL | Logo, main menu headings, round announcements, game over / victory, boss intros, big pop-ups ("Max Ammo!") |
| **Message** | **Special Elite** (typewriter) | Apache 2.0 | Rumors ("They say the power…", "Some say you can gamble…"), "The gates have fallen", the clue note |
| **UI** | **Oswald** | OFL | Ammo, coins, prices, prompts, menus, descriptions, power tasks |

Notes for Part C:
- Special Elite is wide: keep message and clue boxes wide enough, and lines short (~40–45 characters per line max) so long clues don't get tiring.
- The round number in the corner needs to be **big** (IM Fell is thin at small sizes).
- Font sizes are set per role in `balance.py` → `VISUALS` (render each text once and cache it, `00-general-design.md` §3).

---

**Part A status: ✅ done.**

---

## Part B · Look sheet
A written description per thing (silhouette, colors from the palette, size vs hitbox, parts for code animation, animation states), with a few sample SVGs to check the style. The actual SVG files are made during implementation, when each thing is coded.

### B1. Player
- **Generic look:** dark navy coat (`#2e3a5c`), brown hair, skin-colored hands. Seen from above: shoulders (oval), head (circle), two arms reaching forward to the held weapon.
- **Parts:** body, head, left arm + hand, right arm + hand, held weapon (attached to the hands).
- **States (code animation):**

| State | What moves |
|---|---|
| Idle | Slight breathing (body scale) |
| Walk | Shoulder sway |
| Sprint | Weapon lowered, bigger sway (shows you can't shoot) |
| Shoot | Recoil kick of weapon and arms |
| Reload | Weapon dips and tilts |
| Melee swing | Arm swings the melee weapon in an arc |
| Hurt | White flash + small shove |
| Dying | Death animation (→ Part D, game feel) |

### B2. Weapons

**Two drawings per weapon:**
- **Icon** (side view, detailed): HUD, lucky chest menu, upgrade menu, reference page.
- **Held sprite** (top view, small, ~15–30 px long): what the player holds in the world. Mostly the weapon's length and outline, with the **same colors and lights** as the icon so it's recognizable. Glows are added by code.

| Weapon | Look |
|---|---|
| **Pistol** | Shiny metallic gray semi-auto pistol (not a revolver) |
| **Shotgun** | Classic pump shotgun: wood stock and pump, dark metal |
| **Sniper** | Classic bolt-action: wood stock, dark metal, scope |
| **Rifle** | Light gray assault rifle, based on real ones |
| **Rainbow Rifle** | A **big rifle** (bigger than the Rifle), normal rifle shape, **coated in rainbow colors all over**. Small parts (barrel, sights, grip, trigger) stay dark |
| **Pulse Cannon** | Techy, modern: a fat oversized pistol with a flared muzzle, very light gray body, **mint-teal** lights in rings and in the muzzle |
| **Ray Gun** | Alien-style **rifle**: big black curved shell, the two halves **slightly open along the sides**, showing a **red glowing core**. Small red lights on the shell, red tip |
| **Laser Pistol** | Techy: pearl-white casing with steel-blue parts, **electric blue** light strip and muzzle |
| **Slime Gun** | Mechanical, not techy: brown and brass body, a glass tank on top where the **green slime balls** are visible, pipes and a crank |
| **Tech Charge** | Dark block with tape bands, a green circuit board, red and blue wires, and an **amber** light that blinks |
| **Robotic Boomerang** | Same style as the Tech Charge: dark casing, **4 wings** around a **hole in the middle**, amber light strips |
| **Knife** | Classic combat knife |
| **Hammer** | Worn wooden sledgehammer with an iron head |
| **Red Light Saber** | Metal hilt with dark grip rings, glowing red blade (white core, red glow) |

**Shots** (your color language, §A5):
- **Every player shot has a bright white-gold core**; the weapon's color is only the **glow around it**. Enemy shots are solid purple with no white core, so "bright center = mine" always holds.
- **Instant-hit guns** (Pistol, Shotgun, Sniper, Rifle, Rainbow Rifle, Ray Gun, Laser) have no flying bullet. Each shot shows a **muzzle flash**, a **tracer** (a bright streak fading in ~0.05 s, `TRACER_TIME`) and a **spark / hit flash** where it lands.

| Weapon | Shot |
|---|---|
| Pistol, Rifle | Thin white-gold tracer |
| Shotgun | Fan of thin, short pellet tracers |
| Sniper | Thick, long white-gold tracer that stays a bit longer |
| Rainbow Rifle | White-gold tracers with a **red / green / blue** tint glow, cycling per bullet (no purple, reserved for enemy shots) |
| Ray Gun | Full beam to the wall: white core + strong red glow, lingers ~0.15 s (`RAY_BEAM_TIME`) |
| Laser Pistol | Short bolts: white core + electric-blue glow |
| Pulse Cannon | The wave arc: white edge + **mint-teal** glow (mint, not cyan, so it isn't read as an Energy Shield) |
| Slime Gun | A green slime ball with a light highlight and small drips behind it; a splat mark on each bounce *(default)*. Stays **green** (shape tells it apart from poison) |
| Tech Charge | The thrown block, amber light blinking steadily until detonated; explosion = white-gold flash + orange ring |
| Robotic Boomerang | The spinning boomerang with a faint amber motion trail |
| Red Light Saber | A red glowing arc trail on every swing |
| Knife, Hammer | A short pale swing arc *(default)* |

### B3. Creatures

Working names stay **Tank**, **Splasher** and **Latching Hound** until the visuals are final; renaming later only changes display text.

#### Shared rules
- **Seen from above, facing their movement / target**, built from parts the code moves (§B1 idea).
- **Size:** drawn about the size of the hitbox (`03-enemies.md` §7), arms and legs may reach a bit past it. The **Tank** and **Splasher** are drawn noticeably bigger (the Tank's hitbox stays 1.6 tiles, `03-enemies.md` §2). Bat wings reach past their small hitbox.
- **Eyes:** red (`#d8313b`) unless said otherwise.
- **States every creature has:**

| State | Look |
|---|---|
| Walk / fly | Body sway, arms or legs swing (speed matches movement speed) |
| Breaking planks | Repeated strike motion toward the plank, wood chips fly |
| Wind-up | The attack pose builds up + **white flash and orange glow** (§A5). Length = the creature's `windup` |
| Attack | Fast strike out, then back |
| Hurt | Short **white flash** |
| Knocked back | Leans away from the push |
| Stunned | Wobble + small circling stars *(default)* |
| Slowed | **Frost-white** tint at the edges, animation plays slower |
| Death | Falls / collapses and fades out (~0.5 s, `DEATH_FADE_TIME`), details → Part D |
| Energy Shield | A **cyan bubble** around the creature; it cracks and pops when it absorbs a hit |

#### Per creature

| Creature | Look | Parts (moved by code) | Special animation |
|---|---|---|---|
| **Zombie** | Faded brown torn clothes, olive-gray skin (`#a39a6a`), rotten darker patches, a few hair strands. Arms reaching forward, slightly uneven | Body, head, 2 arms + hands | Arms bob out of step while walking |
| **Poison Zombie** | Same shape, **greener skin** and **darker clothes**, glowing **toxic-green** boils and drool | Same as Zombie | Boils pulse slowly; a green drip on its attack |
| **Baby Zombie** | A small zombie with a **big head**, a cream onesie, short arms | Body, head, 2 arms | Fast scurry, bigger bob |
| **Carrier Zombie** | **Bigger and hunched**, rust apron with straps, the **exact Baby Zombie** strapped to its back | Body, head, 2 arms, carried Baby (the Baby's own parts) | Baby wiggles on the back; on death the Baby drops off and becomes the real Baby Zombie |
| **Spider** | **Not classic black**: ochre-brown with dark chevron stripes, **chunky body** (abdomen + head), **thick** legs, a cluster of **pale cream eyes**, small fangs | Abdomen, head, 8 legs | Legs step in alternating sets; fangs open on the wind-up |
| **Web Spider** | The Spider wrapped in **frost-white web**, threads trailing behind | Spider parts + web overlay | Trailing threads sway; webs it drops are frost-white patches (§B5) |
| **Translucent Spider** | The Spider at **35% opacity** (`TRANSLUCENT_ALPHA`); the **eyes stay fully visible** | Spider parts | Flashes to full opacity when hit (`TRANSLUCENT_FLASH_TIME`) |
| **Skeleton** | **Thin, separated bones**: skull, spine, ribs, pelvis, arms in two segments with gaps at the joints | Skull, spine + ribs, pelvis, 2 arms (2 bones each) | Wind-up: the back hand raises a **glowing purple bone**, then throws it (the projectile, §A5) |
| **Bomb Skeleton** | A **baby skeleton** (big skull, tiny bones) with a **classic black bomb** on its back, fuse sparking | Skull, small ribs, 2 arms, bomb | Fuse spark flickers; during the 0.3 s fuse the bomb **flashes white / orange** quickly |
| **Volatile Bomb Skeleton** | Same skeleton; the bomb is **spiked and cracked, glowing orange inside** (different outline, readable mid-fight) | Same | Cracks pulse orange; same fuse flash |
| **Bat** | **Muted dark plum** (`#6a4860`), wide wings, tiny body, small ears | Body, head, 2 wings | Fast wing flap |
| **Zigzag Bat** | **Crooked and lopsided**, one wing torn, a slightly **rosier** shade (`#7d5058`), flies tilted | Same | Uneven flap; the body tilts into each zigzag |
| **Latching Hound** | Lean **mangy hound**: dark gray-brown fur, **bony spine** ridge and ribs showing, open jaws with teeth, glowing red eyes, thin tail | Body, head (jaw), 4 legs, tail | Galloping legs; pounce stretches the body; latched = jaws clamped, body shaking with each drain tick |
| **Tank** *(option B: "Taxidermy Chimera")* | From the Taxidermy Room: a **stuffed bear body** sewn to a **boar head** with tusks and **antlers**, mismatched hide patches, visible **stitches**, tufts of **leaking stuffing**, black **glass eyes** with a glint | Body, head, 2 front paws (claws), 2 back paws | Heavy lumbering sway; wind-up rears the head back; stuffing puffs out when hit |
| **Splasher** *(option A: "Apothecary")* | **Plague-doctor alchemist**: long dark coat with tails, **bone-colored beak mask**, dull glass goggles, a **bandolier of purple flasks** across the chest | Body + coat tails, head (beak), 2 arms, held flask | Wind-up: raises a glowing **purple flask** (the tell), then throws it; the flask is the projectile (§A5) |

Sample SVGs for all of these were checked in the style test (conversation, Part B). Bosses → §B4.

### B4. Bosses

#### Round 10 — Spider Queen ("Brood Mother")
- **Look:** the spider family's ochre-brown and pale cream eye cluster (so the brood clearly belongs to her), but much bigger and pure monster, no costume. A **huge pale, see-through egg-sac abdomen** packed with **visible eggs**, a darker head with chevron marks, **more eyes** than a normal spider, long **hairy legs**.
- **Size:** art ~5 tiles across with legs; collision stays **~2.5 tiles** (`04-rounds-and-difficulty.md` §9.1).
- **Parts:** abdomen (egg sac), head, 8 legs, fangs, eggs (drawn inside the sac, can wobble).

| Moment | Look |
|---|---|
| **Entrance** | A **shadow grows on the floor** with a thread line coming down, then she **drops in** (lands with a small shake). Invulnerable 2 s, like the phase summons |
| **Phase summon** | Rears up, the egg sac **pulses**, eggs inside shift. **Brood egg sacs** appear on the floor: pale cream lumps that **swell and burst** (~1 s) to release the spiders |
| **Web shot** | Wind-up: abdomen tilts toward the player + white / orange tell. The shot is a **purple** glob (enemy shot, §A5) that leaves a **frost-white web patch** where it lands (slow, §A5) |
| **Bite** | Fangs open on the quick wind-up, lunge forward |
| **Ranged / melee mode** | Ranged: keeps distance and strafes, sac held high. Melee: lower, faster leg cycle |
| **HP lock** | While she can't drop below the next phase line, hits show a short **gray shimmer** instead of the white hurt flash *(default)* |
| **Death** | Legs curl in, the egg sac deflates, fades out |

#### Round 20 — the Blob ("Cobalt Cell")
- **Look:** deliberately **out of place** in the mansion, vivid. A giant single cell: **deep electric cobalt jelly** (`#3157ff`), slightly see-through, with a darker **inner membrane**, a **glowing pink nucleus** (`#ff4fae`) that pulses, and tiny pale specks drifting inside. Glossy highlight on top. Its outline wobbles constantly.
- **Size:** art ~3 tiles across; collision ≤ 3 tiles (`04-rounds-and-difficulty.md` §9.2).
- **Parts:** outer body (wobbling outline), inner membrane, nucleus, specks.
- **All 3 attacks are made of its own material:**
  - **Line:** a thick cobalt arm growing along the floor.
  - **Pull:** a thin cobalt tendril following the walking path; its tip grabs the player.
  - **Explosion:** a spiky cobalt burst around the body, droplets flying out.
- **Wind-up tells:** the **nucleus flashes white and glows orange** (the normal tell, §A5, placed on the nucleus); the explosion also shows its **floor ring** first.

| Moment | Look |
|---|---|
| **Entrance** | Oozes up out of the floor as a growing cobalt puddle (~2 s, invulnerable) |
| **Walking** | Body stretches toward the player and pulls itself along |
| **Split** | Swells, nucleus flickers, then bursts into the 16 mini-blobs |
| **Fusing back** | Mini-blobs crawl to the spot and merge into a growing puddle (2 s) |
| **HP lock** | Gray shimmer on hits instead of the white flash *(default)* |
| **Death** | Membrane pops, the jelly collapses into a fading puddle, the nucleus fades last |

- **Mini-blobs** use the same material, each with its own shape: **Hopper** = round with a small pink nucleus, **Leaper** = stretched with two little feet, **Tendril** = trailing a tendril.

### B5. World objects

Mansion materials: wood, brass, iron. Anything that needs **power** has lights that are **off without power and lit with it**. Anything you can use shows a **gold glow** when you're in interact range (§A5).

| Object | Look | States & animation |
|---|---|---|
| **Door** | Wooden double door filling the 5-tile gap, panel insets, brass handles and hinges | Closed → both halves **swing open into the room** (~0.4 s, `DOOR_OPEN_TIME`) when bought; stay open |
| **Ballroom gate** | Wrought-iron bars with gold finials and a central medallion, stone posts | **Slides into the wall** when opening; **slams shut** at the Round 10 lock-in |
| **Barricade** | A dark closet recess behind the wall opening; **2 wooden planks per tile** nailed across it | Each plank on its own: intact → **cracking** while a creature hits it → **falls to the floor** (boards stay as debris for a while, stubs stay on the frame). **Repair:** the plank flies back into place, one per repair tick |
| **Bob wall** | The same planks standing alone in a 9-tile line, a post at each end | Builds in plank by plank; **blinks the last 3 s**, then crumbles |
| **Perk station** | A wooden cabinet with brass corners and a **glass dome** holding a **tonic bottle**, brass plaque on the front | No power: bottle dark. Power on: bottle **glows in its perk's color**. **Each perk has its own bottle color and plaque icon** (picked in Part C together with the HUD perk icons, so they match) |
| **Armor stand** | Round wooden stand with the piece on it (helmet, chestplate, leggings or boots) | **Weak:** dull iron and leather. **Strong:** polished steel with brass trim. 8 stands, one per piece and tier |
| **Upgrade Machine** | A **cast-iron kitchen forge**: stove top with burners, a small anvil, brass gauge and gears | Power on: burners glow, gauge lit. Buying an upgrade throws **sparks** |
| **Specialis Machine** | A **bronze dragon** curled around a brass urn on a round stone base | Power on: dragon's eyes and the urn glow. Dragon's Wrath: a **ring of dragon fire** bursts out from the player to the full radius (`10-machines.md` §3) |
| **Rota Fortunae** | A **flat roulette wheel** on a stone pedestal (seen whole from above), brass rim, red / black segments, a pointer | Shows the wheel you bet on (Even 6/6 or Lopsided 4/8) and **really spins** during the ~3 s spin, together with the HUD wheel panel. Odds and payouts printed on the machine (shown in the menu) |
| **Lucky chest** | Antique wooden chest with brass bands, corners and lock plate | **Locked:** chains crossed over it + padlock, dull. **Active:** gold glow in range. **Rolling:** lid opens, weapon icons (§B2) cycle above it. **Waiting:** the rolled weapon floats above with a **shrinking timer ring**, flickers the last 3 s. **Moving:** chains drop onto the old one, the new one's chains fall off *(default)* |
| **Power switch** | Iron breaker box with 3 bulbs and a big **red lever** | Off: lever down, bulbs dark. Pulling it: lever up, **amber** bulbs light, sparks, then the map's lights **flicker on** (§A6). Unchosen spots are empty floor |
| **Clue note** | A folded, yellowed sheet of paper with typed lines | **Fades in** when revealed (`07-power.md` §3), soft gold glow while it can be picked up |
| **Max Ammo** | A small ammo box full of cartridges, **white-gold glow** (your shots' color) | Bobs up and down; **blinks the last 5 s** (`04-rounds-and-difficulty.md` §7) |
| **Cobweb patch** | A frost-white web on the floor, slightly see-through | Fades out as it decays (`WEB_DURATION`) |

### B6. Props & room tints

#### Props
- **No per-prop design.** Props are decoration in the mansion palette and style (§A3–A4), drawn when each room is built. The room descriptions in `02-map-and-rooms.md` §7 are the reference, and prop tags (`00-general-design.md` §4) tell the renderer which prop a tile group is.
- **The one rule that matters for gameplay:** you must see at a glance whether you can **shoot over** something.
  - **Tall (`O`)**: darker, stronger outline, **bigger drop shadow** (pianos, bookshelves, wardrobes, pillars, statues).
  - **Low (`+`)**: lighter, flatter, **small drop shadow** (tables, benches, beds, desks, hedges, glass cases).
- A tile group without a tag (or a kind with no drawing yet) is drawn as a plain block in the room's furniture color, tall or low look as above.

#### Room tints
**What a tint is:** each room has a **floor material** and a **tint color** laid over its floor and walls at low strength (`ROOM_TINT_STRENGTH` ~10%). It's baked into the pre-rendered map chunks, so it costs nothing at runtime.

**What it means:**
- **Only room identity.** It tells you which room you're in at a glance and makes the rooms feel different. That helps with orientation and with the **power clues**, which talk about rooms.
- **No gameplay meaning.** A tint is never part of the color language (§A5) and is always too weak to be mistaken for a signal (poison, shield, power…).
- **Only the room itself** (floor, walls, props). Never creatures, the player, effects or the HUD.
- **The maps use the same colors:** on the minimap and the Tab map, each unlocked room is drawn in its tint color (locked rooms stay gray, `02-map-and-rooms.md` §8). So the map and the world match.
- The tint doesn't change with power (the lighting changes on top of it, §A6).

| Room | Floor | Tint | Why |
|---|---|---|---|
| **Music Room** *(start)* | Red carpet over dark wood | Warm rose `#ff9a8a` | The reference room: the base mansion look |
| **Ballroom** | Polished light parquet with gold inlay | Pale gold `#ffd98a` | Grandest room, shiny dance floor |
| **Dining Room** | Wood with a long red carpet runner | Honey `#ffb85a` | Warm, candle-lit banquet |
| **Kitchen** | Cream and gray stone tiles | Cool gray `#a8b4c0` | Service wing, plain and cold |
| **Trophy Room** | Dark wood, animal-hide rugs | Olive `#a8b060` | Hunting lodge |
| **Reception Hall** | Soft, low-contrast **cream diamond tiles** with a red runner through the hall | Warm ivory `#efe4cc` | Formal entrance, calm |
| **Library** | Dark wood, worn brown rug | Sepia `#c08a50` | Old paper and leather |
| **Garden** | Grass, gravel paths, stone gazebo | **Moonlight blue** `#6a88ff` (stronger, ~30%: it's the outdoor light, §A6) | Outdoors at night |
| **Taxidermy Room** | Dark wood, faded green-gray carpet | Cold gray-brown `#8a8070` | Dusty and eerie |
| **Master Bedroom** | Wine-colored carpet | Soft rose-wine `#d87890` | Private, plush |
| **Alchemy Lab** | **Circuit-carved stone:** the old ritual stone, carved with circuit-like channels linking the 3 copper columns (a triangle) and the workbench. Dark without power, **glowing amber with power** (§A5: amber = power). The one room that's a bit out of place and techy | Copper `#c0906a` | The oldest, strangest part of the house |

All tints live in `balance.py` → `VISUALS.ROOM_TINTS`, strength in `ROOM_TINT_STRENGTH` (Garden has its own).

### B7. Effects

Weapon shots (B2), creature states (B3), bosses (B4) and objects (B5) are covered above. The rest:

**General**
- **Particle amount: medium.** Every effect has its count / size in `balance.py` → `VISUALS`, so it can be turned down if FPS drops.
- **No shell casings.**

**Hits & deaths**
- **No red blood. Dark ichor** (brown-black `#2a1a14`) for creatures that bleed. Red stays the player's health color.
- **Hit particles match the creature:** dust and ichor drops for zombies, bone chips for skeletons, stuffing tufts for the Tank, jelly droplets for the blob and mini-blobs, chitin bits for spiders, fur for the Hound, feathers-like scraps for bats *(default)*.
- **Corpses fade quickly** (~0.5 s, `DEATH_FADE_TIME`, §B3).
- **Floor marks** (explosion scorch, ichor / slime / purple splats, bullet marks) are **short-lived**: ~10 s then fade (`DECAL_TIME`), with a cap on how many exist at once (`DECAL_MAX`).

**Explosions & splashes**
- **Your Tech Charge:** white-gold flash, orange fireball ring, light smoke.
- **Enemy bombs** (Bomb Skeleton, Volatile): **dirtier and darker**, a heavier black smoke cloud, bone and metal bits flying. So you can tell "my explosion" from "their explosion".
- **Splasher flask:** shatters into a **purple splash ring** with glass bits, leaves a purple splat mark.

**Status effects** (on the creature or player itself, **no screen-edge tints**)
- **Burn** (Slime fire): small **orange flames** on the creature, smoke wisps.
- **Bleed** (Knife stab): dark ichor drips.
- **Poison on the player:** small toxic-green bubbles rising from the player.
- **Slow on the player** (webs, web shot): frost-white wisps at the feet.
- **Hound drain:** a thin red drain line from the player to each latched hound on every tick.

**Weapon extras**
- **Bullets hitting walls / tall obstacles:** sparks + a small dust puff.
- **Sniper headshot crit:** a bigger white-gold spark and a small **"CRIT"** pop-up (UI font).
- **Pulse Cannon charge** (U2): mint-teal glow growing at the muzzle per charge stage *(default)*.
- **Laser overheat:** **steam puffs** from the gun and the gun **glowing hot** while locked.
- **Rainbow Rifle trails:** the **slow trail** is a frost-white shimmer on the floor, the **speed trail** a **rainbow shimmer**.

**Big moments**
- **Power on:** the lights **spread out from the switch room by room** (~1.5 s in total, each room flickering on in turn, §A6).
- **Dragon's Wrath:** a **ring of fire** bursting out from the player to the full radius. Creatures it kills **die normally** (fast fade).
- **Buying a perk:** the player **drinks the tonic** (short animation, arms to the head, bottle in the perk's color); a glow pulse in that color when done.
- **Heaven's TP:** a **quick sparkle fade** out, sparkle fade in at the Music Room.
- **Energy Shield perk** (on the player): a cyan bubble; it **shatters into cyan shards** when it absorbs a hit, then fades back in when it recharges.
- **Golden Bullets lucky kill:** gold flash + the real bonus, "+100" ("+40" on a Bat) (`09-perks.md` §3.5).

**Mood details** (cheap, all on)
- Dust floating in the lamp light, flickering candles and lamps, fireflies in the Garden.

---

**Part B status: ✅ done.**

## Part C · HUD & in-match UI

### C1. Layout
**Compact and clean**: small elements in the corners and edges, the middle of the screen stays free.

| Where | What |
|---|---|
| **Top-left** | **Round number** (big, title font, `#a8323c`) with the **coins** under it (UI font, gold) |
| **Top-center** | **Boss health bar** on boss rounds: wide bar with the **boss's name in the title font** above it |
| **Top-right** | **Minimap** (~200 × 200 px), room name under it |
| **Right, under the minimap** | **Clue panel** (toggled with C) |
| **Left side, middle** | **Non-pausing side panels** (perk station, Upgrade, Specialis, Rota Fortunae menus) and the **Rota Fortunae wheel panel** while it spins (they never show at the same time: the menu closes when you spin) |
| **Center** | **Pausing menus** (lucky chest, power menu and tasks, pause menu) |
| **Upper middle** | **Announcements**: round start/end, "Power restored", "Max Ammo!", boss arrival (title font, short, fade out) |
| **Bottom-left** | From the bottom up: **hearts**, **shields** right above them (Minecraft-style), **perk icons** above the shields |
| **Bottom-center** | **Interaction prompt** ("Press E – Open door: 750"), sitting low, near the bottom edge. Short red refusals ("Not enough coins") briefly replace it |
| **Bottom-right** | **Weapons and ammo**: all slots shown (1, 2, 3 with the perk, Q melee) as small boxes with icon and key, the current one outlined in gold, ammo next to it |

**Why the bottom-center stays empty:** the player is always in the middle of the screen, so a big HUD block there would cover what's below them when they aim down. Only the low, small prompt goes there, and only while you stand next to something.

This places the side panels on the **left** (`10-machines.md` §1 said "side panel" without a side).

### C2. Decisions
- **No "enemies left" counter** (test mode can show it).
- **Custom crosshair** replaces the mouse cursor: a **white-gold dot + ring**. The ring **fills up to show reload progress and melee cooldown**.
- **No hit-direction arrows** at the screen edges.
- **Low HP:** the **hearts blink** + a **heartbeat sound**. No red screen edge.
- **Round number in Roman numerals** (VII, XII…), because IM Fell's old-style digits look thin and odd.
- **Coin gains** ("+25") show next to the coins, **added up over ~0.5 s** (`COIN_POPUP_MERGE_TIME`) so they don't flicker on every hit.
- **Clue panel** stays the minimap's width (~200 px) and just gets **taller** for long clues.

### C3. Perk colors & icons
Each perk has **one color and one symbol**, used in three places: the **bottle** at its station (liquid color), the station's **brass plaque** (a tiny badge), and the **HUD icon**.

**HUD icon:** a **white symbol on a round badge in the perk's color** (style B shading, dark outline). No key letters.
- **Order:** perks in the **order you bought them, left to right**. **Empty slots** at the end, drawn as **faint dashed outlines**.
- **Cooldown ring** around the icon for **Energy Shield** (cyan ring, recharge) and **Bob the Builder?** (pale ring, cooldown).
- **Heaven's TP:** the icon **disappears** when used (its slot becomes an empty outline).

| Perk | Color | Symbol |
|---|---|---|
| Quick Fire | Orange `#e8742a` | A bullet with speed lines |
| Speed | Slate blue `#50709a` | A boot with speed lines |
| More HP | Red `#c8323c` (health) | A heart with a plus |
| +1 Weapon Slot | Emerald green `#2fa860` | A pistol with a plus |
| Golden Bullets | Gold `#d4a430` (color language) | An upright bullet with sparkles |
| Slow Bullets | Frost `#8fb8d4` (color language) | A snowflake |
| +1 Perk Slot | Pink `#e06aa8` | A tonic bottle with a plus (looks honest on purpose: it's the joke perk) |
| Energy Shield | Cyan `#22c4d4` (color language) | A shield |
| Heaven's TP | Lavender `#9a80e0` | A halo over an up arrow |
| Fast Hands | Royal blue `#3a5ed8` | A hand with speed lines |
| Sacrifice of Arms | Dark wine `#7a1a3c` | A dagger pointing down, one drop |
| Barricadman | Plank brown `#8a5a2c` | A hammer over a plank |
| Bob the Builder? | Olive `#9aae3a` | A plank wall |

### C4. In-match menus: shared look & controls
Applies to the **pausing menus** (lucky chest, power menu and tasks, pause menu, centered) and the **side panels** (perk station + replace screen, Sacrifice of Arms gun choice, Upgrade, Specialis, Rota Fortunae, left side).

- **Panel style:** **dark lacquer** (`#251f22`) with a **thin gold border** (`#c39a4c`) and **small corner ornaments**, like the mansion's furniture. Titles in the title font (gold), everything else in the UI font.
- **Behind a pausing menu:** the game is **dimmed to ~70% brightness** (`MENU_DIM`). Side panels don't dim anything (the game keeps running).
- **Opening:** a **quick fade-in (~0.15 s) with a short gold glow on the border** (`MENU_OPEN_TIME`).
- **Closing a side panel by walking away:** it **fades out quickly** (~0.15 s).
- **Controls:** **mouse click** and **number keys (1, 2, 3…)** for the choices.
  - **Pausing menus:** **Esc or E closes**.
  - **Side panels:** **E buys** the selected thing (`10-machines.md` §1), **Esc closes**.
- **Can't afford:** the price is **red** and the button is **grayed out**.
- **Hover:** a **gold outline** + a **soft click sound** (`audio.play("ui_hover")`).

### C5. Hearts, shields & weapon HUD
**Hearts and shields** follow `01-player-core.md` §3–4: 4 pieces each, missing pieces drawn as **broken chunks**, up to **7 hearts** with More HP, **shields in a row right above the hearts**.

**Weapons (bottom-right):** one small box per slot (1, 2, 3, Q) with the weapon's icon and key, the held one outlined in gold. Next to it, the held weapon's ammo:

| Weapon | HUD |
|---|---|
| **Normal guns** | **"6 / 48"** (magazine / reserve) as plain text. No red warnings. |
| **Holstered gun reloading** | A **thin fill bar under that weapon's box**. The held gun's reload shows on the crosshair ring (C2). |
| **Laser Pistol** | A **heat bar with one segment per shot** (7, up to 10 with upgrades), going **white → orange → red**. On overheat it **flashes red with "OVERHEAT"** while it drains (4.7 s). |
| **Red Light Saber** | Battery as text, **"100 kJ"**, **red at ≤20 kJ** (`SABER_LOW_KJ`). At 0: **"0 kJ – hilt"**. |
| **Tech Charge** | Charges left as a number (**"18"**), plus a **small blinking amber dot per placed charge** (right click detonates). |
| **Robotic Boomerang** | No number. The **icon dims while it's flying** and lights up when it's back in your hand. |

### C6. Messages
| Kind | Where | Look | How long |
|---|---|---|---|
| **Round start** | Upper middle | **"Round VII"**, big, title font, with a **low bell** (`audio.play("round_start")`). **No round-end message.** | ~2.5 s (`ROUND_BANNER_TIME`), then fades |
| **Announcements** | Upper middle | Title font: "Power restored", "Max Ammo!", the boss arriving… | ~2 s, fade |
| **First-time hints** | Just under the announcement area | Small box, **message font** (e.g. "Hold E to repair") | **~6 s** (`HINT_TIME`) **or until you do the thing** |
| **Refusals** | Where the interaction prompt is | Short red text ("Not enough coins") | ~1.5 s |
| **Coin gains** | Next to the coins | "+25", merged over ~0.5 s (C2) | Short |

- **First-time hints** show **once per save file** (stored in the save file, Part D) and can be **turned off in settings**.
- **One message at a time** in the upper middle: the next one **waits**. **Announcements go before hints.**

### C7. Texts
All wording (upgrade and perk descriptions, prompts, hints, announcements, refusals) lives in **[`12b-texts.md`](12b-texts.md)**. Rule: **words only, no numbers or stats**.

## Part D · Menus, game flow, save file & game feel

All menus use the C4 look (dark lacquer, thin gold border, corner ornaments, gold hover outline + click sound).

### D1. Main menu
- **Background:** a **dark, slowly moving view of the mansion**: dim room, flickering candles, now and then a zombie shambling past, a slow camera drift. Drawn with the normal game renderer (no extra art).
- **Title:** **"MORTUI"**, big, title font.
- **Items:** **Play · Presentation · Settings · Controls · Quit**. No best round shown here.
- **Controls** page: the controls list only (`00-general-design.md` §2). No weapon stats and no bestiary *(for now)*.

### D2. Game flow
1. **Play** → choose **Easy** or **Hard**.
2. **A short fade-in** (~0.5 s), straight into the Music Room, then the **"Round I"** banner. **No intro text.**
3. **Pause menu** (Esc, centered, game dimmed): **Resume · Settings · Quit match**. Quit asks once: *"Quit this match? It won't be saved."* *(default)*
4. **Death:** a **short slow-motion** (~0.5 s, `DEATH_SLOWMO_TIME`), the screen **fades to dark** (~1.5 s, `DEATH_FADE_TO_BLACK`), and **"Mortuus es"** appears in the title font (`#a8323c`). Then the stats screen.
5. **Victory** (the Round 20 boss dies): the same screen with a **gold title**, *"Vicisti"* ("you have won") *(default)*. The match ends. **No endless mode.**

### D3. Stats screen (game over & victory)
- **Round reached · Kills · Coins earned · Coins spent · Time · Favorite weapon** (the one with the most kills).
- A small **"New best!"** when you beat your best round for that difficulty *(default)*.
- Buttons: **Play again** (same difficulty) · **Main menu**.

### D4. Settings
- **Volume:** master / music / effects.
- **Window or fullscreen.**
- **Hints** on/off (C6).
- **Screen shake** on/off.
- **FPS counter** on/off.
- **No key remapping** *(for now)*: controls are fixed.
- Reachable from the main menu and the pause menu. Changes apply at once and are saved.

### D5. Save file
- **`save.json` next to the game.** Holds:
  - the **settings**
  - the **best round per difficulty**
  - the **power hint counter** (`POWER_HINT_MATCHES`, `07-power.md` §2)
  - the **first-time hints already seen** (C6)
- **Matches can't be saved mid-way**: one match is played in one sitting.
- A missing or broken file is replaced by defaults, without crashing *(default)*.

### D6. Game feel
All code, strengths in `balance.py` → `VISUALS`.

| Effect | Decision |
|---|---|
| **Screen shake** | **Small.** Only for **explosions**, **boss slams** and **you getting hit**. Your own shots never shake the screen. Can be turned off (D4). |
| **Hit pause** | **Never.** |
| **Damage numbers** | **None.** Only "CRIT", "+100" (Golden Bullets) and coin gains. |
| **Gun kick** | The held gun **jerks back a little on each shot**, more for the **Shotgun** and **Sniper** (`GUN_KICK` per weapon). |
| **Already decided** | Hit flash on creatures, knockback pop, muzzle flash and tracers, plank bits, death fades, wind-up tells (Part B), low-HP hearts blink + heartbeat (C2). |
