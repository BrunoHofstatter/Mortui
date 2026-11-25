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
| **Pistol** | Hits harder. More ammo. | **Double barrel:** every click fires a second, weaker bullet. Hits harder, bigger magazine. | The second bullet hits as hard as the first. Hits harder, more ammo. |
| **Shotgun** | Hits harder. More ammo. | **More pellets** in the same spread. Hits harder, bigger magazine. | **Glancing stun:** creatures grazed by only a pellet or two are stunned. Hits harder, more ammo. |
| **Sniper** | Hits harder. More ammo. | **Pierces even more** creatures in a line. Hits harder, bigger magazine. | **Headshots:** hit a creature dead center for a critical hit. Hits harder, more ammo. |
| **Rifle** | Hits harder. More ammo. | **Fires even faster.** Hits harder, bigger magazine. | **Lone target:** extra damage to creatures with no others nearby. Hits harder, more ammo. |
| **Rainbow Rifle** | Hits harder. More ammo. | **Slow trail:** some bursts leave a rainbow trail that slows creatures. Hits harder, bigger magazine. | **Speed trail:** a second trail that makes you faster when you touch it. Hits harder, more ammo. |
| **Pulse Cannon** | Hits harder. More ammo. | **Charge:** hold to fire a wave that reaches farther. Hits harder, bigger magazine. | **Recall:** right click pulls the wave back for a second hit. Hits harder, more ammo. |
| **Ray Gun** | Hits harder. More ammo. | **Rear shot:** right click fires a weaker ray behind you. Hits harder, bigger magazine. | The rear shot hits at full strength. Hits harder, more ammo. |
| **Laser Pistol** | Hits harder. More shots before it overheats. | **Heat damage:** the hotter it gets, the harder it hits. Hits harder, more shots before it overheats. | **Heat speed:** the hotter it gets, the faster you move while holding it. Hits harder, more shots before it overheats. |
| **Slime Gun** | Hits harder. More ammo. | **Fire:** shots that bounce first set creatures on fire. More bounces, hotter fire. Hits harder, bigger magazine. | **Spreading fire:** burning creatures set their neighbors on fire. Hits harder, more ammo. |
| **Tech Charge** | Hits harder. More charges. | **Mini charge:** throw a second, smaller charge before you detonate. Hits harder, more charges. | **Double blast:** every charge explodes twice. Hits harder, more charges. |
| **Robotic Boomerang** | Hits harder. | **Spin:** right click while it's stopped to make it spin and shred what it touches. Hits harder. | **Vortex:** the spin lasts longer and pulls creatures in. Hits harder. |
| **Knife** | Hits harder. Pushes harder. | **Light feet:** you move faster while holding the knife. Hits harder, pushes harder. | **Stab:** right click for a heavy stab. The creature bleeds until it dies. Hits harder, pushes harder. |
| **Hammer** | Hits harder. Pushes harder. | **Full swing:** hits all the way around you. Hits harder, pushes harder. | **Stun:** everything you hit is stunned. Hits harder, pushes harder. |
| **Red Light Saber** | Hits harder. A bigger battery. | **Block:** right after a hit lands, attacks from the front are blocked. Hits harder, bigger battery. | **Reflect:** blocked attacks hit back the one who sent them, much harder. Hits harder, bigger battery. |

**Upgrade panel header** (above the track): the weapon's name and the upgrade's name, e.g. *"Shotgun · Glancing stun"*. U1 has no name: *"Shotgun · Upgrade I"*.

---

## 3. Perks (station descriptions)

| Perk | Description |
|---|---|
| **Quick Fire** | Every weapon fires faster. |
| **Speed** | Walk and sprint faster. |
| **More HP** | Extra hearts, filled right away. |
| **+1 Weapon Slot** | Carry an extra gun. |
| **Golden Bullets** | Now and then a kill is lucky and pays a bonus. |
| **Slow Bullets** | Every hit slows the creature for a moment. |
| **+1 Perk Slot** | Gives you an extra perk slot. |
| **Energy Shield** | A bubble that blocks one hit, then recharges. |
| **Heaven's TP** | Press T to escape to the Music Room. Works once. |
| **Fast Hands** | Much faster reloads and weapon swaps. |
| **Sacrifice of Arms** | Give up a weapon slot. Everything you do hits much harder. |
| **Barricadman** | Repair barricades much faster, for more coins. |
| **Bob the Builder?** | Press B to build a plank wall in front of you. |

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
| First time sprinting | You can't shoot while sprinting. |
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
| Round 10 boss arrives | The Brood Mother wakes. |
| Round 20 boss arrives | The Cobalt Cell seeps in. |
| Power tries used up | Try again. (`07-power.md`) |
| Rumor after round 1 (first 2 matches, message font) | They say the power can only be in the Library, the Taxidermy Room or the Master Bedroom. Someone left a note about it somewhere near the start. |
| Rumor after round 8 (message font) | Some say you can gamble all your coins in the lab... |

---

## 7. Refusals
Short red text where the interaction prompt is, ~1.5 s.

| When | Text |
|---|---|
| Not enough coins | Not enough coins |
| Needs power | Needs power |
| Perk already owned | Already owned |
| Locked chest | The lucky chest is in the [Room]. |
| Taking a gun with full slots while holding melee | Hold a gun to replace it. |
| Heaven's TP during the Round 10 fight | Heaven is closed. |
| Repair with a creature inside | Can't repair now |
| Rota Fortunae while it spins | The wheel is still spinning. |
| Dragon's Wrath already used | Used this round |
| Ammo refill with full ammo | Ammo already full |
