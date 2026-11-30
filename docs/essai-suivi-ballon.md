# Essai : suivi du ballon et découpage des échanges

Rédigé le 30/11/2026. À faire sur un PC perso, jamais sur le PC du travail.

## But
Savoir si un modèle spécialisé suit le ballon sur nos vidéos et découpe les échanges tout seul.
C'est la première brique de stats automatiques. Les actions (réception, attaque, bloc) viendront après, si ce test est bon.

## Ce qu'on sait déjà
- Test du 30/11/2026 : en lisant des images fixes (3 par seconde), une IA généraliste voit le ballon et les numéros de dos, mais pas qui gagne le point ni le détail des touches. Cette voie est abandonnée.
- Projet retenu : `asigatchov/fast-volleyball-tracking-inference` (GitHub, licence MIT). Suivi du ballon sans carte graphique, puis découpage des échanges.
- Seuls sa notice et sa liste de dépendances ont été lues, pas tout son code. C'est du code externe : il reste dans son propre dossier, hors de `volley-video`.
- Il demande Python 3.14 ou plus ; `uv` l'installe tout seul si besoin.

## Règles pendant l'essai
- Une commande à la fois, dans PowerShell. Vérifier le résultat attendu avant de passer à la suivante.
- Ne rien copier de ce dossier d'essai dans `volley-video`, ne rien pousser sur GitHub.
- L'extrait vidéo reste dans le dossier d'essai. Ne pas écrire le lien du match dans un fichier du dépôt (dépôt public).

## Étapes

1. Vérifier le PC. Attendu : `desktop-679iotr` ou `furbify-h3umeic`.
```powershell
hostname
```

2. Récupérer le projet. Attendu : « Cloning into … », sans erreur (taille du téléchargement non vérifiée).
```powershell
git clone https://github.com/asigatchov/fast-volleyball-tracking-inference.git "$env:USERPROFILE\Documents\Projets\essai-suivi-ballon"
```

3. Entrer dans le dossier. Attendu : l'invite se termine par `essai-suivi-ballon>`.
```powershell
cd "$env:USERPROFILE\Documents\Projets\essai-suivi-ballon"
```

4. Installer `uv`. Attendu : « Successfully installed uv-… » ou « Requirement already satisfied ».
```powershell
python -m pip install --user uv
```

5. Installer les dépendances. Attendu : plusieurs minutes, une liste de paquets installés, aucune ligne « error ».
```powershell
python -m uv sync
```

6. Vérifier l'installation sur la vidéo d'exemple du projet. Attendu : un fichier `output\gtu_20250316_002\ball.csv`.
```powershell
python -m uv run src/inference_onnx_seq_gray_v2.py --video_path examples/gtu_20250316_002.mp4 --model_path models/VballNetFastV1_seq9_grayscale_233_h288_w512.onnx --output_dir output --only_csv
```

7. Télécharger 40 secondes de notre match (15:00 à 15:40). Remplacer `LIEN_DU_MATCH`. Attendu : `extrait.mp4`, environ 10 Mo. Commande vérifiée le 30/11/2026.
```powershell
yt-dlp --ignore-config -f "bv*[height<=1080][vcodec^=avc1]+ba/b[height<=1080]" --download-sections "*15:00-15:40" --force-keyframes-at-cuts --merge-output-format mp4 -o "extrait.%(ext)s" "LIEN_DU_MATCH"
```

8. Suivre le ballon sur notre extrait. Attendu : `ball.csv` et une vidéo `predict.mp4` dans `output\extrait\`.
```powershell
python -m uv run src/inference_onnx_seq_gray_v2.py --video_path extrait.mp4 --model_path models/VballNetFastV1_seq9_grayscale_233_h288_w512.onnx --output_dir output
```

9. Calculer les échanges. Attendu : des fichiers `track_….json` dans `output\extrait\tracks\`.
```powershell
python -m uv run src/track_calculator.py --csv_path output/extrait/ball.csv --output_dir output
```

10. Produire la vidéo des échanges seuls. Attendu : `output\extrait\combined.mp4`.
```powershell
python -m uv run src/track_processor.py --video_path extrait.mp4 --output_dir output
```

## Ce qu'il faut regarder
- `predict.mp4` : le repère suit-il le ballon, y compris quand il monte haut et quand il passe devant les joueurs ?
- `combined.mp4` : retrouve-t-on les deux échanges de l'extrait (le premier de 4 s à 17 s environ, le second à partir de 30 s environ), sans les temps morts ?

## Ensuite
- Si le suivi est bon : essayer le modèle plus précis `models/VballNetV4c_seq9_grayscale_20260908_213829.onnx` à l'étape 8 (non vérifié avec ce script), puis une mi-temps entière.
- Si le suivi est mauvais : noter où il décroche (ballon haut, fond clair, joueurs devant) avant d'aller plus loin.
- Dans tous les cas : reporter le résultat dans `ETAT.md`.
