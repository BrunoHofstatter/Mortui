MORTUI
======

A top-down survival shooter set in a haunted mansion: survive 20 rounds of creatures,
open the mansion room by room, turn the power back on and beat the bosses.
Made with Python 3.14 and pygame-ce.


WHAT'S IN THIS ZIP
------------------
  Mortui/    the game, ready to run (no Python needed)
  design/    the design documents (start with 00-general-design.md)
  source/    the source code (main.py, mortui/, balance.py, tests/, tools/ ...)


START THE GAME
--------------
1. Unzip the whole zip first (don't run it from inside the zip).
2. Open the Mortui folder and double-click Mortui.exe.
3. Windows may show "Windows protected your PC" because the exe isn't signed.
   Click "More info" -> "Run anyway". Some antivirus programs ask too; allow it.

Main menu: Play (Easy / Hard), Presentation, Settings, Controls, Quit.
"Presentation" is the guided tour used for the class presentation: pick a part, then a slide.
PageDown / PageUp (or the on-screen arrows) move between slides, Backspace restarts a slide,
Esc goes back to the slide list.


CONTROLS
--------
  Move ..................... W A S D
  Aim ...................... mouse
  Shoot / swing ............ left click (hold for automatic guns)
  Weapon action ............ right click (some weapons and upgrades)
  Sprint ................... hold Shift
  Reload ................... R
  Interact ................. E (hold to repair a barricade, press to buy / open / read)
  Weapon slots ............. 1 / 2 / 3, mouse wheel cycles guns
  Melee weapon ............. Q
  Big minimap .............. hold Tab
  Clue panel ............... C
  Dispose chest weapon ..... F
  Perks .................... T (Heaven's TP), B (Bob the Builder?)
  Pause .................... Esc


RUN FROM THE SOURCE (optional)
------------------------------
Needs Python 3.14 (Windows: the "py" launcher).
  cd source
  py -m pip install pygame-ce
  py main.py                    play
  py main.py --test             test mode: console (~ or F1), dev keys, panels
The music isn't in source/ to keep the zip small: copy Mortui/assets/music into
source/assets/music if you want it (the game runs silently without it).

Game values (damage, prices, rounds ...) live in balance.py, next to Mortui.exe and in source/.
They're loaded at start, so they can be changed without rebuilding the exe.
