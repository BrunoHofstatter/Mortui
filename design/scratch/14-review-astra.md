1. **Problem:** The presentation build can be accepted as the submission while round 20 still has a substitute ending.  
   **Where:** §0, §2.6 and slices 23, 34–37. General design §§1, 17 and 19; rounds §9.2.  
   **Why it matters:** Slice 23 can pass with an ordinary wave clear. The designed win requires killing the blob, and the final playthrough on both difficulties is marked optional. A fresh Windows account can also share machine-wide dependencies with the development account.  
   **Fix:** Keep slice 23 as the class-demo build. Give final submission a required gate after the designed win works on both difficulties. Test its zip on a separate Windows machine or clean VM without Python, and record the backup against the presentation actually shipping.

2. **Problem:** The round-20 handoff removes the working substitute one slice too soon and describes the wrong HP lock.  
   **Where:** §2.6 and slices 34–35. Rounds §9.2, especially “Barricade waves” and “Skipping split 2.”  
   **Why it matters:** Slice 34 switches to event-driven waves, but three triggers depend on splitting or fusing in slice 35. Slice 35 also groups 75% and 25% under “HP lock.” Locking at 25% prevents the explicitly allowed kill during the ten seconds after fusion.  
   **Fix:** Keep the wave-clear ending on the normal play path while slice 34 exposes the hunting boss through `r20_tunnel`. Switch the normal director in slice 35. Test a kill during the ten-second window, killing all sixteen mini-blobs, and immediate cleanup of remaining creatures and queued waves.

3. **Problem:** A click-through class demonstration depends on features that its existing chapters do not use.  
   **Where:** §0 and slices 13–23. Implementation brief §3 and general design §17.  
   **Why it matters:** The first working part selector is in slice 22. Once combat, doors and the chest work, the team still cannot rehearse those chapters from the menu until it has finished eight perks, several more weapons and the settings screen. A deadline anywhere in that interval leaves a playable game without its presentation controls.  
   **Fix:** Add the part selector and a Presentation entry to the basic start screen once two chapters are playable. Rehearse those in the executable and append chapters as each feature lands. Keep final sequencing, captions and recording in the presentation milestone.

4. **Problem:** The plan changes the authoritative round data.  
   **Where:** §2.5, slice 6 and §9 item 1. Rounds §8 and the implementation brief §1.  
   **Why it matters:** Copying the table into `balance.py` and putting a pointer in the design file reverses the documented ownership. An edit to the approved round table can then leave both the source game and the executable running stale numbers.  
   **Fix:** Load the existing round table through `balance.ROUNDS` in source and package that same data for the executable. If packaging requires generating a copy, verify exact equality in `dev.validate` and the build. Keep interim boss timing outside the source table, where both boss intervals are intentionally `None`.

5. **Problem:** The map bake and navigation rules do not define how an open doorway replaces the underlying wall.  
   **Where:** §§2.3 and 2.7, slices 0, 3–7 and 19. Map design §§3–5 and `MapData.rooms_at()`.  
   **Why it matters:** All eleven doors and both gates in the actual map consist entirely of `#` tiles. An open-door sprite can expose a baked wall, and a floor-only neighbor array or a raw `#` ray test still treats the opening as solid. Plank rows are also `#`, although a creature must be able to exit.  
   **Fix:** Reserve door, gate and plank footprints when baking chunks. Give physics, shots, visibility and navigation explicit rules for their current state. On the real Music–Dining door, test walking, shooting and spawn reachability before and after purchase. Test the one-way closet exit separately.

6. **Problem:** The slice-6 command sequence cannot verify a complete match.  
   **Where:** Slice 6, “Done when.” Dev design §§5.3–5.4, 11 and 18.  
   **Why it matters:** `--smoke` advances each scenario for three game seconds, which is the entire opening grace period in `r1_basic`. A longer idle `--run` supplies no attacks. A live player can die, and an invulnerable idle player leaves enemies alive. Neither proves that queues drain or the round ends.  
   **Fix:** Keep the real four-shot human acceptance test. Add a bounded director test that consumes actual spawns through the damage path, advances the clock, and asserts each transition through victory on Easy and Hard. Give both intermediate boss substitutes an explicit trigger. This requires no gameplay bot.

7. **Problem:** The three-weapon starter chest admits an empty legal roll.  
   **Where:** §2.6 and slice 13. Lucky chest §§1–4.  
   **Why it matters:** A player can own two of the three chest guns and dispose of the third. Normal and Eliminate must then exclude all three. Even on the first visit, eliminating three out of three leaves nothing to draw. A simple `min()` on the selection count cannot fix the empty pool.  
   **Fix:** Introduce enough weapons before exposing all four paid options, or explicitly disable options with no legal outcome before payment. In reduced-pool builds, cap elimination at `eligible_count - 1`. Exercise the owned-two/disposed-third case and assert that a refused roll leaves coins and uses intact.

8. **Problem:** A regular player can pay for upgrade effects that the executable does not implement.  
   **Where:** §2.6 and slices 18, 23–25. Weapons §6 and texts §2.  
   **Why it matters:** Slice 18 sells general-only U2/U3 upgrades while using descriptions that promise effects such as extra pellets or a rear shot. That mismatch survives into the class build.  
   **Fix:** Track availability per weapon and tier. Sell a tier once its described effect works, keep the pistol and knife available for the demonstration, and verify that an unavailable tier cannot debit coins.

9. **Problem:** Flow-field consumers can receive a field for the wrong player position or no usable target at all.  
   **Where:** §2.7 and slices 4, 6, 19 and 34. Rounds §3.2 and §9.  
   **Why it matters:** The plan lets creatures use the previous field during a rebuild, but wave selection requires current walking distances at wave start. A teleport or gate closure can make the previous result entirely wrong. A boss field rooted at the player also has no legal root when the player hugs a wall closer than the boss radius.  
   **Fix:** Identify each completed field by destination tile and map-state revision. Make wave selection wait for the matching plain-distance field. For boss steering, direct the boss toward a reachable clearance-valid point near the player. Test a wave immediately after teleport or gate closure and a boss chasing a player against a wall.

10. **Problem:** The universal completion check fails before gameplay development begins and can hang later.  
   **Where:** §1, §4 and slices 0–1. Dev design §§7 and 11.  
   **Why it matters:** Slice 0 requires `dev.check`, `dev.validate` and `--smoke`, which first exist in slice 1. Later, a scenario that pauses at a menu cannot reach a smoke deadline measured only in game time.  
   **Fix:** Give slice 0 its own executable, map-load and pytest gate, or implement the minimal checker there. Keep documented gameplay-time semantics for `--run` and `--shots`. Give smoke tests a bounded runner-tick budget and a diagnostic identifying the scenario and pause owner when an expected transition fails.

11. **Problem:** The room-darkness rendering path specifies an unsupported surface format.  
   **Where:** §2.3, slices 7 and 10. Visual design A6–A7.  
   **Why it matters:** I reproduced this with the installed pygame-ce 2.5.8. `smoothscale` on a one-byte-per-pixel surface raises `ValueError`; the same test succeeds with 24- and 32-bit surfaces. [pygame-ce transform reference](https://pyga.me/docs/ref/transform.html#pygame.transform.smoothscale)  
   **Fix:** Keep the one-byte room values as logical data if desired. Build the visible lightmap in a reusable 24- or 32-bit surface before smooth-scaling and multiplying. Exercise a room fade in the hidden renderer.

12. **Problem:** The performance gate measures the small starting room and can hide the metric it asks the tester to record.  
   **Where:** §2.7, slices 4 and 12, risks R1–R2. Map design §§1–2 and dev design §10.  
   **Why it matters:** Slice 4 precedes door purchasing. Its ordinary `cap26` run exercises roughly 1,519 Music Room tiles against a claimed 24,737-floor-tile budget. F10 also hides F2, and fixed simulation time cannot establish real frame rate.  
   **Fix:** Run a fixture with the mansion unlocked, move the player across tiles, and record wall-clock update, flow-build and frame times to a log with diagnostics hidden. Keep the Music Room crowd check for combat. Repeat the full-map measure when flying and boss fields arrive.

13. **Problem:** Several slices exceed the stated one-thread limit, and the optional handoffs omit the information needed to split them safely.  
   **Where:** §1, slice 1 and the slices 24–38 table. Implementation brief §§3–4.  
   **Why it matters:** Slice 1 combines console, command validation, scenarios, clocks, RNG, debugging UI, crash reporting and automation before the first enemy. At the other end, slice 33 combines three independent task screens, including a circuit generator. The optional rows omit files, balance sections and most pass conditions. Their advertised arbitrary order also lets `slot_swap` run before its placed Tech Charge and flying Boomerang exist.  
   **Fix:** Split the test harness at independently runnable milestones and give Relay Logic its own slice. Give each resulting slice a status row, prerequisites, files, balance sections, command, expected result and applicable pytest check. Require 29 before the full `slot_swap` check in 30, and 34 before 35.

14. **Problem:** The firing-lane acceptance metric rejects correct weapons.  
   **Where:** Slices 3 and 14. Weapons §§5.2–5.3 and dev design §13.5.  
   **Why it matters:** The documented lane reports damage over 3 or 10 seconds. An unupgraded laser fires seven 34-damage shots before a 4.7-second lock, so the first three seconds yield at most 238 damage, about 79 DPS. Its correct *burst* figure is about 189. Section 5.2 also has no melee rows.  
   **Fix:** Measure shot damage and inter-shot timestamps on an infinite-HP target during uninterrupted fire. Compare that burst measurement to §5.2, check reload and overheat separately in the sustained windows, and use §5.3 for melee.

15. **Problem:** The early test scenarios lack the resources or content their instructions require.  
   **Where:** Slices 11 and 15. `04-rounds-list.py`, power §5 and dev design §14.  
   **Why it matters:** Round 4 includes Bomb Skeletons, implemented in slice 12, so slice 11 cannot pass “rounds 3–6 play with real creatures.” The specified `power_flow` starts with 875 coins, exactly one activation fee, while the slice-15 walkthrough asks the tester to fail three times and pay again.  
   **Fix:** Check the specific finished creatures and drops in slice 11, then verify all rounds 3–6 with real creatures after slice 12. In `power_flow`, assert that the second purchase is refused, grant another 875 with the existing command, then buy again through the switch.

16. **Problem:** The power-hint counter needs a normal save five slices before it exists.  
   **Where:** Slices 16 and 21. Power §2 and menus D5.  
   **Why it matters:** The round-one rumor added in slice 16 must stop after the first two matches across launches. The only save supplied beforehand is the in-memory test save. A player restarting the ordinary game cannot check that rule until slice 21.  
   **Fix:** Introduce the minimal normal-save counter with the rumor, or move the persistent rumor and its acceptance test to slice 21. Start three normal matches across relaunches and verify that test-mode matches do not consume the counter.

17. **Problem:** Audio is required before its entry point exists.  
   **Where:** §1, §8 and slices 0–9. General design §§16 and 19.  
   **Why it matters:** The per-slice rules require audio hooks for new actions, but `audio.py` first appears in slice 9. Pistol shots, hits and repairs must either omit their hooks or rely on special cases until then.  
   **Fix:** Add the silent event consumer and `audio.play(key)` entry point in foundations. Register each feature’s event with it when that feature ships. Keep sound files, mixing and polish in slice 9.

18. **Problem:** The plan overrides Bob’s wall rule and misses its boss interaction.  
   **Where:** §9 item 5 and slice 31. Perks §3.13 and enemies §5.  
   **Why it matters:** The one-tile exception applies to leaving a barricade closet. Bob’s wall explicitly calls for a two-tile, four-plank opening and says bosses break it in one hit. The proposed interpretation would let a bat halve the opening cost.  
   **Fix:** Use separate passage rules for a closet and Bob’s wall. Check that a small creature clears four planks to make a new wall opening, a boss breaks the wall in one hit, and neither action pays repair coins.

19. **Problem:** The minimap acceptance rule forbids the chest’s required location reveal.  
   **Where:** Slices 8 and 13. Map design §8 and lucky chest §5.  
   **Why it matters:** Slice 8 says the minimap never displays an unseen object. When the active chest moves, both maps must show its destination immediately, even in an unseen room. The slice-8 invariant would reject the correct implementation.  
   **Fix:** Track discovery separately from the active chest’s announced position. Force a legal move to an unseen room and check both maps while verifying that other stations in that room stay hidden.

20. **Problem:** The frozen build does not prove the presentation order is editable outside the executable.  
   **Where:** §§2.5 and 3, slices 22–23. General design §17.  
   **Why it matters:** The external loader explicitly names `balance.py` and `dev/scenarios.py`, but the part list is in `dev/presentation.py`. Building the zip and cycling through its default order can pass even if the program imports a bundled copy and ignores edits next to the executable.  
   **Fix:** Load the external part list through the validated data loader. In the unpacked build, swap two parts, change one caption, relaunch without rebuilding, and verify the order and caption in Presentation mode.
