"""Fenetre de telechargement d'une video YouTube.

Un match va dans le dossier matchs/, une autre video dans Telechargements/YouTube.
Les reglages de qualite sont dans yt-dlp.conf, les couleurs dans charte/vbg-theme.css.
"""
import glob
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import unicodedata
import winreg
from datetime import datetime
import tkinter as tk
from tkinter import messagebox, ttk

ICI = os.path.dirname(os.path.abspath(__file__))
MATCHS = os.path.join(ICI, "matchs")
SANS_CONSOLE = subprocess.CREATE_NO_WINDOW
SANS_INFO = "Titre : -\nDurée : -\nVidéo : -\nAudio : -"
LIEN_VIDEO = re.compile(
    r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?\S*v=|live/|shorts/)|youtu\.be/)[\w-]+\S*$"
)


def completer_path():
    """Ajoute le PATH enregistre dans Windows (outils installes apres l'ouverture de session)."""
    cles = (
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
        (winreg.HKEY_CURRENT_USER, "Environment"),
    )
    for racine, chemin in cles:
        try:
            with winreg.OpenKey(racine, chemin) as cle:
                valeur = winreg.QueryValueEx(cle, "Path")[0]
        except OSError:
            continue
        os.environ["PATH"] += os.pathsep + os.path.expandvars(valeur)


def dossier_autres():
    """Sous-dossier YouTube du dossier Telechargements de Windows."""
    try:
        with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as cle:
            base = os.path.expandvars(
                winreg.QueryValueEx(cle, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
    except OSError:
        base = os.path.join(os.path.expanduser("~"), "Downloads")
    return os.path.join(base, "YouTube")


def couleurs():
    with open(os.path.join(ICI, "charte", "vbg-theme.css"), encoding="utf-8-sig") as f:
        return dict(re.findall(r"--vbg-([\w-]+):\s*(#[0-9A-Fa-f]{6})", f.read()))


def nom_du_match(date, adversaire):
    """Renvoie 'aaaa-mm-jj_adversaire', ou None si les deux champs sont vides."""
    date, adversaire = date.strip(), adversaire.strip()
    if not date and not adversaire:
        return None
    if not date or not adversaire:
        raise ValueError("Remplis la date ET l'adversaire, ou laisse les deux vides.")
    for modele in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            jour = datetime.strptime(date, modele)
            break
        except ValueError:
            pass
    else:
        raise ValueError("Date non comprise. Écris-la ainsi : 14/11/2026.")
    simple = unicodedata.normalize("NFKD", adversaire).encode("ascii", "ignore").decode()
    simple = re.sub(r"[^a-z0-9]+", "-", simple.lower()).strip("-")
    if not simple:
        raise ValueError("Nom d'adversaire non utilisable.")
    return f"{jour:%Y-%m-%d}_{simple}"


def nombre(valeur, decimales=1):
    """Nombre au format francais : 12,3"""
    return f"{valeur:.{decimales}f}".replace(".", ",")


def taille(octets):
    if octets >= 1e9:
        return f"{nombre(octets / 1e9, 2)} Go"
    if octets >= 1e6:
        return f"{nombre(octets / 1e6)} Mo"
    return f"{nombre(octets / 1e3, 0)} Ko"


def duree(secondes):
    minutes, secondes = divmod(int(secondes), 60)
    heures, minutes = divmod(minutes, 60)
    if heures:
        return f"{heures}:{minutes:02d}:{secondes:02d}"
    return f"{minutes}:{secondes:02d}"


def nom_codec(code):
    for debut, nom in (("avc", "H.264"), ("h264", "H.264"), ("vp09", "VP9"), ("vp9", "VP9"),
                       ("av01", "AV1"), ("hev", "H.265"), ("hvc", "H.265"), ("mp4a", "AAC"),
                       ("opus", "Opus")):
        if code.startswith(debut):
            return nom
    return code


def description(info):
    """Texte sur la video (titre, duree) et la qualite choisie par yt-dlp."""
    video, audio = [], []
    entete = ["Titre : " + (info.get("title") or "non précisé"),
              "Durée : " + (duree(info["duration"]) if info.get("duration") else "non précisée")]
    largeur, hauteur = info.get("width"), info.get("height")
    if largeur and hauteur:
        video.append(f"{min(largeur, hauteur)}p ({largeur} × {hauteur})")
    if info.get("fps"):
        video.append(f"{info['fps']:g} images/s".replace(".", ","))
    if info.get("vcodec") not in (None, "none"):
        video.append(nom_codec(info["vcodec"]))
    if info.get("dynamic_range") not in (None, "SDR"):
        video.append(info["dynamic_range"])
    if info.get("vbr"):
        video.append(f"{nombre(info['vbr'] / 1000)} Mbit/s")
    if info.get("acodec") not in (None, "none"):
        audio.append(nom_codec(info["acodec"]))
    if info.get("abr"):
        audio.append(f"{info['abr']:.0f} kbit/s")
    if info.get("asr"):
        audio.append(f"{nombre(info['asr'] / 1000)} kHz")
    canaux = info.get("audio_channels")
    if canaux:
        audio.append({1: "mono", 2: "stéréo"}.get(canaux, f"{canaux} canaux"))
    lignes = entete + ["Vidéo : " + (" · ".join(video) or "non précisé"),
                       "Audio : " + (" · ".join(audio) or "non précisé")]
    if info.get("filesize_approx"):
        lignes.append("Taille estimée : " + taille(info["filesize_approx"]))
    return "\n".join(lignes)


class Application:
    def __init__(self, racine):
        self.racine = racine
        self.c = couleurs()
        self.messages = queue.Queue()
        self.processus = None
        self.occupe = False
        self.dernier_lien = ""
        self.construire()
        self.coller_si_youtube()
        racine.bind("<FocusIn>", lambda e: self.coller_si_youtube())
        racine.bind("<Return>", lambda e: self.lancer())
        racine.protocol("WM_DELETE_WINDOW", self.fermer)
        racine.after(100, self.lire_messages)

    # ---------- Interface ----------
    def construire(self):
        c, r = self.c, self.racine
        r.title("Télécharger une vidéo")
        r.configure(bg="white")
        r.resizable(False, False)

        entete = tk.Frame(r, bg=c["noir"], padx=20, pady=12)
        entete.pack(fill="x")
        self.logo = tk.PhotoImage(file=os.path.join(ICI, "charte", "logo-vbg.png"))
        tk.Label(entete, image=self.logo, bg=c["noir"]).pack(side="left", padx=(0, 18))
        titres = tk.Frame(entete, bg=c["noir"])
        titres.pack(side="left")
        for texte, couleur in (("TÉLÉCHARGER", "white"), ("UNE VIDÉO YOUTUBE", c["orange"])):
            tk.Label(titres, text=texte, bg=c["noir"], fg=couleur,
                     font=("Arial", 18, "bold")).pack(anchor="w")

        corps = tk.Frame(r, bg="white", padx=20, pady=16)
        corps.pack(fill="both")
        corps.columnconfigure(0, weight=1)
        corps.columnconfigure(1, weight=2)

        def etiquette(texte, ligne, colonne=0, couleur=c["texte"]):
            tk.Label(corps, text=texte, bg="white", fg=couleur, font=("Arial", 10, "bold")).grid(
                row=ligne, column=colonne, sticky="w", pady=(0, 3))

        def champ(**options):
            return tk.Entry(corps, font=("Arial", 11), relief="solid", bd=1, fg=c["texte"],
                            highlightthickness=2, highlightbackground="white",
                            highlightcolor=c["orange"], **options)

        etiquette("Lien de la vidéo YouTube", 0)
        self.lien = champ(width=56)
        self.lien.grid(row=1, column=0, columnspan=2, sticky="we", ipady=4)
        self.bouton_coller = self.bouton(corps, "Coller", self.coller)
        self.bouton_coller.grid(row=1, column=2, padx=(8, 0), sticky="we")

        self.type = tk.StringVar(value="match")
        choix = tk.Frame(corps, bg="white")
        choix.grid(row=2, column=0, columnspan=3, sticky="w", pady=(12, 0))
        for texte, valeur in (("Match de volley", "match"), ("Autre vidéo", "autre")):
            tk.Radiobutton(choix, text=texte, value=valeur, variable=self.type,
                           command=self.changer_type, bg="white", activebackground="white",
                           fg=c["texte"], selectcolor="white", font=("Arial", 10, "bold"),
                           cursor="hand2").pack(side="left", padx=(0, 18))

        self.aide = tk.Label(corps, bg="white", fg=c["gris"], font=("Arial", 9))
        self.aide.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 4))
        etiquette("Date (14/11/2026)", 4)
        etiquette("Adversaire", 4, 1)
        self.date = champ(width=14, disabledbackground=c["fond"])
        self.date.grid(row=5, column=0, sticky="we", padx=(0, 8), ipady=4)
        self.adversaire = champ(disabledbackground=c["fond"])
        self.adversaire.grid(row=5, column=1, columnspan=2, sticky="we", ipady=4)

        self.bouton_go = tk.Button(
            corps, text="TÉLÉCHARGER", command=self.lancer, font=("Arial", 12, "bold"),
            bg=c["orange"], fg="white", activebackground=c["orange-texte"],
            activeforeground="white", disabledforeground="white", relief="flat",
            cursor="hand2", pady=8)
        self.bouton_go.grid(row=6, column=0, columnspan=2, sticky="we", pady=(16, 10))
        self.bouton_annuler = self.bouton(corps, "Annuler", self.annuler)
        self.bouton_annuler.configure(state="disabled")
        self.bouton_annuler.grid(row=6, column=2, sticky="nswe", padx=(8, 0), pady=(16, 10))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("VBG.Horizontal.TProgressbar", background=c["orange"],
                        troughcolor=c["fond"], bordercolor=c["filet"],
                        lightcolor=c["orange"], darkcolor=c["orange"])
        self.barre = ttk.Progressbar(corps, style="VBG.Horizontal.TProgressbar", maximum=100)
        self.barre.grid(row=7, column=0, columnspan=3, sticky="we")

        self.vitesse = tk.Label(corps, text="Vitesse : -", bg="white", fg=c["texte"],
                                font=("Arial", 10), anchor="w")
        self.vitesse.grid(row=8, column=0, columnspan=3, sticky="we", pady=(6, 0))

        self.etat = tk.Label(corps, text="Colle un lien puis clique sur Télécharger.", bg="white",
                             fg=c["texte"], font=("Arial", 10, "bold"), justify="left",
                             anchor="w", wraplength=480)
        self.etat.grid(row=9, column=0, columnspan=3, sticky="we", pady=8)

        self.qualite = tk.Label(corps, text=SANS_INFO, bg=c["fond"], fg=c["texte"],
                                font=("Arial", 10), justify="left", anchor="w", padx=10, pady=6,
                                wraplength=460)
        self.qualite.grid(row=10, column=0, columnspan=3, sticky="we", pady=(0, 8))

        self.journal = tk.Text(corps, height=4, width=60, font=("Consolas", 8), bg=c["fond"],
                               fg=c["gris"], relief="flat", wrap="word", state="disabled")
        self.journal.grid(row=11, column=0, columnspan=3, sticky="we")
        self.journal.bind("<Button-1>", lambda e: self.journal.focus_set())

        self.bouton_dossier = self.bouton(corps, "", self.ouvrir_dossier)
        self.bouton_dossier.grid(row=12, column=0, columnspan=3, sticky="e", pady=(10, 0))
        self.changer_type()
        self.lien.focus_set()

    def changer_type(self):
        match = self.type.get() == "match"
        for entree in (self.date, self.adversaire):
            entree.configure(state="normal" if match else "disabled")
        self.aide.configure(text="Facultatif : pour nommer le fichier" if match else
                            "Rangée dans Téléchargements\\YouTube, avec le titre de la vidéo")
        self.bouton_dossier.configure(
            text="Ouvrir le dossier des matchs" if match else "Ouvrir le dossier des vidéos")

    def bouton(self, parent, texte, action):
        return tk.Button(parent, text=texte, command=action, font=("Arial", 10),
                         bg=self.c["fond"], fg=self.c["texte"], relief="solid", bd=1,
                         cursor="hand2", padx=10)

    def presse_papiers(self):
        try:
            return self.racine.clipboard_get().strip()
        except tk.TclError:
            return ""

    def coller(self):
        self.remplir(self.presse_papiers())

    def coller_si_youtube(self):
        texte = self.presse_papiers()
        if (not self.occupe and not self.lien.get() and texte != self.dernier_lien
                and LIEN_VIDEO.match(texte)):
            self.remplir(texte)

    def remplir(self, texte):
        if not self.occupe:
            self.lien.delete(0, "end")
            self.lien.insert(0, texte)

    def afficher(self, texte, couleur="texte"):
        self.etat.configure(text=texte, fg=self.c[couleur])

    def noter(self, ligne):
        self.journal.configure(state="normal")
        self.journal.insert("end", ligne + "\n")
        self.journal.delete("1.0", "end-200l")
        self.journal.see("end")
        self.journal.configure(state="disabled")

    def ouvrir_dossier(self):
        dossier = MATCHS if self.type.get() == "match" else dossier_autres()
        os.makedirs(dossier, exist_ok=True)
        os.startfile(dossier)

    # ---------- Telechargement ----------
    def lancer(self):
        if self.occupe:
            return
        lien = self.lien.get().strip()
        if not LIEN_VIDEO.match(lien):
            self.afficher("Erreur : ce n'est pas le lien d'une vidéo YouTube. Sur YouTube : "
                          "Partager, puis Copier.", "negatif")
            return
        match = self.type.get() == "match"
        try:
            nom = nom_du_match(self.date.get(), self.adversaire.get()) if match else None
        except ValueError as erreur:
            self.afficher(f"Erreur : {erreur}", "negatif")
            return
        if nom and os.path.exists(os.path.join(MATCHS, nom + ".mp4")):
            self.afficher(f"Erreur : {nom}.mp4 existe déjà. Rien n'a été téléchargé.", "negatif")
            return
        programme = shutil.which("yt-dlp")
        manquants = [o for o in ("yt-dlp", "ffmpeg", "deno") if not shutil.which(o)]
        if manquants:
            self.afficher("Erreur : outil introuvable : " + ", ".join(manquants), "negatif")
            return

        commande = [programme, "--encoding", "utf-8", "--newline", "--no-quiet", "--no-simulate",
                    "--progress", "--progress-delta", "0.5",
                    "--progress-template",
                    "download:PROGRES=%(info.vcodec)s|%(progress.{status,downloaded_bytes,"
                    "total_bytes,total_bytes_estimate,speed,eta,elapsed})j",
                    "--print", "before_dl:INFO=%(.{title,duration,width,height,fps,vcodec,vbr,"
                    "dynamic_range,acodec,abr,asr,audio_channels,filesize_approx})j",
                    "--print", "after_move:FICHIER=%(filepath)s"]
        if nom:
            commande += ["-o", f"matchs/{nom}.%(ext)s"]
        elif not match:
            # pas de -P : yt-dlp ne lirait plus le yt-dlp.conf du projet
            dossier = dossier_autres().replace("%", "%%")
            commande += ["-o", os.path.join(dossier, "%(title).150s [%(id)s].%(ext)s")]
        commande += ["--", lien]

        self.occupe = True
        self.dernier_lien = lien
        self.bouton_go.configure(state="disabled", text="EN COURS…")
        self.journal.configure(state="normal")
        self.journal.delete("1.0", "end")
        self.journal.configure(state="disabled")
        self.barre["value"] = 0
        self.existait, self.fichier = False, ""
        self.annule, self.crees, self.processus = False, [], None
        self.bouton_annuler.configure(state="normal")
        self.octets, self.temps = 0, 0
        self.vitesse.configure(text="Vitesse : -")
        self.qualite.configure(text=SANS_INFO)
        self.afficher("Recherche de la vidéo…")
        threading.Thread(target=self.telecharger, args=(commande,), daemon=True).start()

    def telecharger(self, commande):
        """Tourne a part : n'agit sur la fenetre que par la file de messages."""
        try:
            self.processus = subprocess.Popen(
                commande, cwd=ICI, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                creationflags=SANS_CONSOLE)
            if self.annule:  # clic sur Annuler avant le demarrage
                self.arreter()
            for ligne in self.processus.stdout:
                self.messages.put(("ligne", ligne.rstrip()))
            self.messages.put(("fin", self.processus.wait()))
        except OSError as erreur:
            self.messages.put(("ligne", f"ERROR: {erreur}"))
            self.messages.put(("fin", 1))

    def lire_messages(self):
        while not self.messages.empty():
            genre, valeur = self.messages.get()
            if genre == "ligne":
                self.traiter_ligne(valeur)
            else:
                self.terminer(valeur)
        self.racine.after(100, self.lire_messages)

    def traiter_ligne(self, ligne):
        if ligne.startswith("FICHIER="):
            self.fichier = ligne[len("FICHIER="):]
            return
        try:
            if ligne.startswith("PROGRES="):
                codec, donnees = ligne[len("PROGRES="):].split("|", 1)
                self.avancer(codec, json.loads(donnees))
                return
            if ligne.startswith("INFO="):
                self.qualite.configure(text=description(json.loads(ligne[len("INFO="):])))
                return
        except (ValueError, TypeError):
            pass  # ligne inattendue : elle reste lisible dans le journal
        self.noter(ligne)
        # fichiers fabriques par ce telechargement, a effacer en cas d'annulation
        cree = re.match(r"\[download\] Destination: (.+)$", ligne)
        if cree:
            chemin = cree.group(1)
            self.crees += [chemin, chemin + ".part", chemin + ".ytdl"]
        fusion = re.match(r'\[Merger\] Merging formats into "(.+)"$', ligne)
        if fusion:
            base, extension = os.path.splitext(fusion.group(1))
            self.crees.append(f"{base}.temp{extension}")
        if ligne.startswith(("[Merger]", "[VideoRemuxer]")):
            self.afficher("Assemblage de l'image et du son…")
        deja = re.match(r"\[download\] (.+) has already been downloaded", ligne)
        # les morceaux image/son (.f299.mp4) repris apres coupure ne comptent pas
        if deja and not re.search(r"\.f[\w-]+\.\w+$", deja.group(1)):
            self.existait = True

    def avancer(self, codec, p):
        fait = p.get("downloaded_bytes") or 0
        total = p.get("total_bytes") or p.get("total_bytes_estimate")
        if p.get("status") == "finished":
            if p.get("elapsed"):
                self.octets += total or fait
                self.temps += p["elapsed"]
            if total or fait:
                self.barre["value"] = 100
            return
        quoi = "du son" if codec == "none" else "de l'image"
        if total:
            pourcent = min(100, 100 * fait / total)
            self.barre["value"] = pourcent
            self.afficher(f"Téléchargement {quoi} : {pourcent:.0f} %")
        else:
            self.afficher(f"Téléchargement {quoi}…")
        morceaux = ["Vitesse : " + (taille(p["speed"]) + "/s" if p.get("speed") else "-"),
                    taille(fait) + (f" sur {taille(total)}" if total else "")]
        if p.get("eta") is not None:
            morceaux.append("reste " + duree(p["eta"]))
        self.vitesse.configure(text="  ·  ".join(morceaux))

    def annuler(self):
        if not self.occupe or self.annule:
            return
        if not messagebox.askyesno(
                "Annuler",
                "Arrêter et effacer tout ce qui a déjà été téléchargé pour cette vidéo ?\n\n"
                "Pour reprendre plus tard : réponds Non, puis ferme la fenêtre."):
            return
        if not self.occupe:  # termine pendant que la question etait affichee
            return
        self.annule = True
        self.bouton_annuler.configure(state="disabled")
        self.afficher("Annulation…")
        self.arreter()

    def arreter(self):
        """Arrete yt-dlp et les programmes qu'il a lances."""
        if self.processus and self.processus.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.processus.pid)],
                           capture_output=True, creationflags=SANS_CONSOLE)

    def effacer_incomplets(self):
        """Renvoie les noms des fichiers qui n'ont pas pu etre supprimes."""
        restes = []
        chemins = [os.path.join(ICI, c) for c in self.crees]
        # videos en direct rediffusees : un petit fichier par morceau (.part-Frag12)
        for chemin in [c for c in chemins if c.endswith(".part")]:
            chemins += glob.glob(glob.escape(chemin) + "-Frag*")
        for chemin in chemins:
            try:
                os.remove(chemin)
            except FileNotFoundError:
                pass
            except OSError:
                restes.append(os.path.basename(chemin))
        return restes

    def terminer(self, code):
        if self.annule and code != 0:
            restes = self.effacer_incomplets()
            self.barre["value"] = 0
            self.vitesse.configure(text="Vitesse : -")
            if restes:
                self.afficher("Annulé, mais à supprimer à la main : " + ", ".join(restes),
                              "negatif")
            else:
                self.afficher("Téléchargement annulé. Fichiers incomplets supprimés.")
        elif code != 0:
            self.afficher("Erreur : le téléchargement a échoué. Copie le message ci-dessous "
                          "pour le montrer à Claude.", "negatif")
        elif self.existait:
            self.afficher("Attention : cette vidéo était déjà dans le dossier. Rien de nouveau "
                          "n'a été téléchargé.", "negatif")
        else:
            self.barre["value"] = 100
            nom = os.path.basename(self.fichier) or "dossier matchs"
            self.afficher(f"Terminé : {nom}", "positif")
            if self.temps:
                self.vitesse.configure(
                    text=f"Vitesse moyenne : {taille(self.octets / self.temps)}/s  ·  "
                         f"{taille(self.octets)} en {duree(self.temps)}")
            self.lien.delete(0, "end")
            self.date.delete(0, "end")
            self.adversaire.delete(0, "end")
        self.processus = None
        self.occupe = False
        self.bouton_go.configure(state="normal", text="TÉLÉCHARGER")
        self.bouton_annuler.configure(state="disabled")

    def fermer(self):
        if self.processus and self.processus.poll() is None:
            if not messagebox.askyesno(
                    "Téléchargement en cours",
                    "Arrêter le téléchargement et fermer ?\n"
                    "Il reprendra si tu relances le même lien avec le même nom."):
                return
            self.arreter()
        self.racine.destroy()


def main():
    try:
        import ctypes
        # identite propre dans la barre des taches (meme valeur que creer-raccourcis.ps1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VBG.Telechargeur")
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texte net sur ecran agrandi
    except (OSError, AttributeError):
        pass
    completer_path()
    racine = tk.Tk()
    try:
        racine.iconbitmap(default=os.path.join(ICI, "charte", "logo-vbg.ico"))
    except tk.TclError:
        pass  # icone absente : la fenetre s'ouvre quand meme
    try:
        Application(racine)
    except Exception as erreur:  # sans console, une erreur serait invisible
        messagebox.showerror("Télécharger un match", str(erreur))
        raise
    racine.mainloop()


if __name__ == "__main__":
    main()
