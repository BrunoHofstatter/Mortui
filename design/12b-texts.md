# Mortui — 12b · Texts

> All player-facing text in a match: upgrade and perk descriptions, interaction prompts, first-time hints, announcements and refusals. Where and how they show → `12-hud-menus-visuals.md` (C4 menus, C6 messages).
> Chest weapon descriptions → `06-lucky-chest.md` §3. Clue texts → `07-power-clues.md`. Power task instructions → `08-power-tasks.md`.
> **Drafts:** edit freely. Lines marked **(check)** depend on a rule that may still change.

---

## 1. Writing rules

- **No numbers or stats at all.** Words only ("hits harder", not "+34%").
- **Short:** two lines at most in a panel, one line for prompts and refusals.
- **Plain, with a bit of flavor where it fits** (like the chest lines: *"Devastating up close. Useless at range."*).
- **+1 Perk Slot** sounds completely honest. That's the joke.
- **Fonts:** descriptions, prompts and refusals in the UI font. Rumors, hints and the clue note in the message font. Big announcements in the title font (`12-hud-menus-visuals.md` A8).

---

## 2. Weapon upgrades

Every upgrade also includes the weapon's **general upgrade** (`05-weapons.md` §6.2). The second sentence of each line says what that part does.

- **Normal guns:** U1 "Hits harder. More ammo.", U2 "...Hits harder, bigger magazine.", U3 "...Hits harder, more ammo."
- **Special weapons** have their own general upgrade (heat, charges, battery, push).

| Weapon | U1 | U2 | U3 |
|---|---|---|---|
| **Pistol** | More damage, more ammo. (boring, I know) | **Double barrel:** every click fires a second, weaker bullet. More damage, bigger magazine | The second bullet hits as hard as the first. And more damage and ammo... |
| **Shotgun** | More damage, more ammo. (yeah, just the same) | **More pellets** in the same spread. More damage, bigger magazine | **Glancing stun:** creatures grazed by only a pellet or two are stunned. And more damage and ammo... |
| **Sniper** | More damage, more ammo. (classic) | **Pierces even more** creatures in a line. More damage, bigger magazine | **Headshots:** hit a creature dead center for a critical hit. And more damage and ammo... |
| **Rifle** | More damage, more ammo. (has to be boring) | **Fires even faster.** More damage, bigger magazine | **Lone target:** extra damage the less creatures are nearby the one being hit. And more damage and ammo... |
| **Rainbow Rifle** | More damage, more ammo. (lame) | **Slow trail:** some bursts leave a rainbow trail that slows creatures. More damage, bigger magazine | **Speed trail:** a second trail that makes you faster when you touch it. And more damage and ammo... |
| **Pulse Cannon** | More damage, more ammo. (same thing?) | **Charge:** hold to fire a wave that reaches farther. More damage, bigger magazine | **Recall:** right click pulls the wave back for a second hit. And more damage and ammo... |
| **Ray Gun** | More damage, more ammo. (omg again?) | **Rear shot:** right click fires a weaker ray behind you. More damage, bigger magazine | The rear shot hits at full strength. And more damage and ammo... |
| **Laser Pistol** | More damage and more shots before it overheats | **Heat damage:** the hotter it gets, the harder it hits. Hits harder, more shots before it overheats. | **Heat speed:** the hotter it gets, the faster you move while holding it. Hits harder, more shots before it overheats. |
| **Slime Gun** | More damage, more ammo. (just the same) | **Fire:** shots that bounce first set creatures on fire. More bounces, hotter fire. More damage, bigger magazine | **Spreading fire:** burning creatures set their neighbors on fire. And more damage and ammo... |
| **Tech Charge** | More damage, more charges (yeah more ammo) | **Mini charge:** throw a second, smaller charge before you detonate. More damage, more charges | **Double blast:** every charge explodes twice. And more damage and charges...|
| **Robotic Boomerang** | More damage (no ammo to increase) | **Spin:** right click while it's stopped to make it spin and shred what it touches. More damage | **Vortex:** the spin lasts longer and pulls creatures in. And more damage and damage... |
| **Knife** | More damage and more knockback | **Light feet:** you move faster while holding the knife. More damage, more knockback | **Stab:** right click for a heavy stab. The creature bleeds until it dies. And more damage and am-knockback... |
| **Hammer** | More damage and more knockback | **Full swing:** hits all the way around you. More damage, more knockback | **Stun:** everything you hit is stunned. And more damage and am-knockback... |
| **Red Light Saber** | More damage and larger battery (basically more ammo)| **Block:** right after a hit lands, attacks from the front are blocked. More damage, more kilo Joules | **Reflect:** blocked attacks hit back the one who sent them, much harder. And more damage and battery... |

**Upgrade panel header** (above the track): the weapon's name and the upgrade's name, e.g. *"Shotgun · Glancing stun"*. U1 has no name: *"Shotgun · Upgrade I"*.

---

## 3. Perks (station descriptions)

| Perk | Description |
|---|---|
| **Quick Fire** | They just fire faster |
| **Speed** | You can run around faster (pretty cool) |
| **More HP** | More HP |
| **+1 Weapon Slot** | You can carry 3 guns!! 3! 3! (one more) |
| **Golden Bullets** | Every once in a while, killing something gives COINS |
| **Slow Bullets** | They get slow a little when hit |
| **+1 Perk Slot** | Gives you an extra perk slot |
| **Energy Shield** | A little bubble that blocks one hit, then recharges |
| **Heaven's TP** | Press T to tp to HEAVEN (Music room) - consumable |
| **Fast Hands** | You reload faster, and swap weapons faster |
| **Sacrifice of Arms** | -1 weapon slot, but you deal more damage (insane) |
| **Barricadman** | You become a man that repairs barricades faster and gets more coins |
| **Bob the Builder?** | What does he even do? builds walls I guess? |

**Station states:** *"Owned"* · *"Needs power"* · price in red when you can't afford it (C4).

**Replace screen:**
- Title: *"Your perk slots are full"*
- Line: *"Choose a perk to give up."*
- Warning when a weapon slot is lost: *"You'll lose your Ray Gun (U2)."* (`09-perks.md` §1)

**Sacrifice of Arms gun choice:** *"Choose the gun you give up. Its upgrades are lost."*

---

## 4. Interaction prompts
Bottom-center, UI font. Format: **"Press E – [action]: [price]"**. No price when it's free.

| Thing | Prompt |
|---|---|
| Door | Press E – Open door: 750 |
| Ballroom gate (before round 10) | *Locked* (no E) **(check)** |
| Broken barricade | Hold E – Repair |
| Barricade with a creature inside | Can't repair now |
| Armor stand | Press E – Buy [Iron Helmet]: 350 |
| Armor stand, already owned or better | Already wearing better |
| Lucky chest (active) | Press E – Lucky Chest |
| Lucky chest, rolled weapon waiting | Press E – Take [Ray Gun] · F – Dispose |
| Lucky chest (locked) | Press E – Where is the chest? |
| Power switch (power off) | Press E – Restore power |
| Clue note | Press E – Pick up the note |
| Perk station | Press E – [Quick Fire]: 1,000 |
| Upgrade Machine | Press E – Upgrade Machine |
| Specialis Machine | Press E – Specialis |
| Rota Fortunae | Press E – Rota Fortunae |
| Any power machine without power | Needs power |

---

## 5. First-time hints
Message font, small box under the announcement area. **Once per save file**, ~6 s or until you do the thing, can be turned off in settings (`12-hud-menus-visuals.md` C6).

| When | Hint |
|---|---|
| Match start (first match) | Survive. Creatures crawl out of the barricades. |
| First broken barricade in range | Hold E to repair. Every plank pays. |
| First time near a closed door | Spend coins to open doors and reach new rooms. |
| First time sprinting | You can't shoot while sprinting (too op ) |
| First armor stand in range | Armor never breaks. Each piece makes hits hurt less. |
| First lucky chest seen | The lucky chest rolls a weapon. Pay more to leave less to luck. |
| First rolled weapon waiting | E takes it. F throws it away. |
| Clue note picked up | Press C to show or hide the note. |
| First power switch seen | Pass a task at the switch to bring the power back. |
| First perk station without power | Perks need power. |
| Round 2 start (first match) | Hold Tab to see the whole map. |
| First Hound latched on you | Knife it off, or shoot it dead. **(check)** |
| First time holding the Laser Pistol | It never needs reloading. Don't let it overheat. |
| First time holding the Tech Charge | Left click throws. Right click detonates. Keep your distance. |
| First time holding the Boomerang | Click to throw. Click again to call it back. |
| First Upgrade Machine in range | Upgrade any weapon you own, not only the one in your hands. |

---

## 6. Announcements
Upper middle, title font, ~2 s, one at a time (C6). Rumors use the message font.

| When | Text |
|---|---|
| Round start | Round VII |
| Power on | The lights return. |
| Max Ammo drop | Max Ammo! |
| Lucky chest moved | The lucky chest moved to the Garden. |
| Round 10 gates open | The gates have fallen. The Ballroom awaits. (`04-rounds-and-difficulty.md`) |
| Round 10 boss arrives | The Brood Mother wakes (Spider Queen) |
| Round 20 boss arrives | The Cobalt Cell seeps in (Bloblous Blob) |
| Power tries used up | Try again. (`07-power.md`) |
| Rumor after round 1 (first 2 matches, message font) | They say the power can only be in the Library, the Taxidermy Room or the Master Bedroom. Someone left a note about it somewhere near the start. |
| Rumor after round 8 (message font) | Some say you can gamble all your coins in the lab... |

---

## 7. Refusals
Short red text where the interaction prompt is, ~1.5 s.

| When | Text |
|---|---|
| Not enough coins | Not enough coins (you're poor) |
| Needs power | Needs power |
| Perk already owned | Already owned |
| Locked chest | The lucky chest is in the [Room]. |
| Taking a gun with full slots while holding melee | Hold a gun to replace it. |
| Heaven's TP during the Round 10 fight | i cant let you do that right now, sorry :( |
| Repair with a creature inside | Can't repair now |
| Rota Fortunae while it spins | The wheel is still spinning. |
| Dragon's Wrath already used | Used this round |
| Ammo refill with full ammo | Ammo already full |
