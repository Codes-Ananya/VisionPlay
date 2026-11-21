# Architecture

OpenCV captures camera or replay video on a worker thread. It resizes and optionally mirrors the RGB frame before MediaPipe Pose Landmarker (two poses) and Hand Landmarker (four hands) run. The adapter associates each detected hand with at most one visible pose wrist. A bounded latest-frame slot feeds the renderer and tracker. Synthetic mode sends observations directly into the same tracker.

The tracker accepts normalized observations, rejects poor-confidence or invalid landmarks, smooths hand positions, and assigns temporary IDs using nearest torso centers with a grace period. Tracking IDs are local to the process. Crossings and extended occlusion can cause identity changes. A round freezes while an active ID is missing and opens the pause menu after sustained loss.

The console consumes snapshots and switches explicitly between navigation and gameplay. Each switch clears both interpreters. Navigation emits point, select, scroll, or browse events. During play the gameplay interpreter emits only the actions declared by the selected game, plus the deliberate pause gesture.

## Adding a game

Add a GameType to the registry in `visionplay/games.py` with a stable key, allowed player counts, description, color, and action set. Implement spawning, scoring, and game-specific motion in the round engine. Use normalized coordinates and a seeded random generator. Add original artwork through the renderer in `visionplay/ui.py`. Tests can construct a Round with a controlled clock and actions, or drive the same console state machine using the input replay format. The current registry shares one round implementation. A strategy interface would be appropriate before adding games with substantially different lifecycle requirements.

SQLite stores a versioned schema for preferences, nicknames, and match results. Saving a round uses the match and player IDs as an idempotency key. Video remains in memory. The application log and database are local to the user's profile.
