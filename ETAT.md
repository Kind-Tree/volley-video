# État du projet (13/12/2026)

## Fait
- Outils installés sur le PC principal : yt-dlp, ffmpeg, Deno, Python.
- 13/12 : outil de téléchargement sorti dans le projet voisin `outil-telecharger-video` ; il range toujours les matchs dans `matchs/`.
- Vérifié à l'écran : téléchargement d'une « autre vidéo » en 4K, icône dans la barre des tâches.
- Tout est sur GitHub.

- Téléchargement « Match de volley » réussi sur une rediffusion de 3 h 15 (1080p H.264, image et son vérifiés).

## Pas encore testé
- Montage (`montage.py`) sur une vidéo YouTube (1080p H.264, puis 4K VP9).

## En cours
- Essai du suivi du ballon (`docs/essai-suivi-ballon.md`) sur desktop-679iotr : étape 1 faite, étape 2 (`git clone`) donnée mais pas encore lancée. Relire les scripts téléchargés avant les étapes qui les exécutent (5 et suivantes).
- Installation sur le second PC : savoir si le dossier y est déjà relié à GitHub (`git pull`) ou s'il faut le cloner, puis installer les outils manquants. Raccourcis : voir `outil-telecharger-video`.

## À corriger
- `CLAUDE.md` du projet dit que le dossier n'est pas un dépôt git : c'est faux.
- Les règles globales (dépôt claude-config) classent encore volley-video « en pause ».

## Prochaine étape
Lancer l'étape 2 de l'essai du suivi du ballon. Ensuite : tester un montage sur le match téléchargé avec deux ou trois lignes « temps + commentaire ».
