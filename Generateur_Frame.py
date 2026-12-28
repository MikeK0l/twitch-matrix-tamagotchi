import os
import unicodedata
from PIL import Image

# ==========================================
#              CONFIGURATION
# ==========================================
DOSSIER_SOURCE = r"D:\MIKAEL\04_ ELECTRONIQUE\ARDUINO\ECRAN_TWITCH\Image_General"
FICHIER_SORTIE = os.path.join(DOSSIER_SOURCE, "frames.h")
TAILLE_CIBLE = (64, 64)

# Extensions d'images acceptées
EXTENSIONS_VALIDES = (".jpg", ".jpeg", ".png", ".bmp")

def nettoyer_nom_c(nom):
    """Enlève les accents, espaces et caractères spéciaux pour faire un nom C++ valide."""
    nom_sans_accent = ''.join(
        c for c in unicodedata.normalize('NFD', nom)
        if unicodedata.category(c) != 'Mn'
    )
    return nom_sans_accent.lower().replace(" ", "_").replace("-", "_")

def rgb888_to_rgb565(r, g, b):
    """Convertit un pixel RGB 24 bits en uint16_t RGB565 (format attendu par drawRGBBitmap)."""
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

def generer_header():
    if not os.path.exists(DOSSIER_SOURCE):
        print(f"❌ Le dossier source n'existe pas : {DOSSIER_SOURCE}")
        return

    with open(FICHIER_SORTIE, "w", encoding="utf-8") as f:
        f.write("#ifndef FRAMES_H\n")
        f.write("#define FRAMES_H\n\n")
        f.write("#include <Arduino.h>\n\n")

        # Parcourt tous les sous-dossiers d'Image_General
        dossiers = sorted([
            d for d in os.listdir(DOSSIER_SOURCE)
            if os.path.isdir(os.path.join(DOSSIER_SOURCE, d))
        ])

        for dossier in dossiers:
            chemin_dossier = os.path.join(DOSSIER_SOURCE, dossier)
            nom_etat = nettoyer_nom_c(dossier)

            # Récupère et trie les images du sous-dossier
            fichiers_img = sorted([
                img for img in os.listdir(chemin_dossier)
                if img.lower().endswith(EXTENSIONS_VALIDES)
            ])

            if not fichiers_img:
                print(f"⚠️ Aucune image trouvée dans : {dossier}")
                continue

            print(f"🔄 Traitement de l'état '{dossier}' ({len(fichiers_img)} frames)...")
            f.write(f"// ==========================================\n")
            f.write(f"// ETAT : {dossier.upper()}\n")
            f.write(f"// ==========================================\n\n")

            noms_tableaux_frames = []

            for idx, nom_fichier in enumerate(fichiers_img, start=1):
                chemin_img = os.path.join(chemin_dossier, nom_fichier)
                nom_var = f"{nom_etat}_frame_{idx:02d}"
                noms_tableaux_frames.append(nom_var)

                # Ouvre l'image, convertit en RGB et s'assure qu'elle est bien en 64x64
                img = Image.open(chemin_img).convert("RGB")
                if img.size != TAILLE_CIBLE:
                    img = img.resize(TAILLE_CIBLE, Image.Resampling.NEAREST)

                pixels = list(img.getdata())

                f.write(f"const uint16_t {nom_var}[4096] PROGMEM = {{\n")
                for i in range(0, len(pixels), 16):
                    ligne = pixels[i:i+16]
                    valeurs_hex = [f"0x{rgb888_to_rgb565(r, g, b):04X}" for (r, g, b) in ligne]
                    f.write("    " + ", ".join(valeurs_hex) + ",\n")
                f.write("};\n\n")

            # Crée le tableau de pointeurs pour cet état
            f.write(f"const uint16_t* const anim_{nom_etat}[] = {{\n")
            f.write("    " + ",\n    ".join(noms_tableaux_frames) + "\n")
            f.write("};\n")
            f.write(f"const int NB_FRAMES_{nom_etat.upper()} = {len(noms_tableaux_frames)};\n\n")

        f.write("#endif // FRAMES_H\n")

    print(f"\n✅ Fichier généré avec succès :\n{FICHIER_SORTIE}")

if __name__ == "__main__":
    generer_header()