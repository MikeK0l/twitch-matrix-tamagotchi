## 📄 Datasheets & Documentation

| Composant | Datasheet |
| :--- | :--- |
| **Adafruit MatrixPortal S3 (ESP32-S3)** | [Consulter le PDF](https://cdn-learn.adafruit.com/downloads/pdf/adafruit-matrixportal-s3.pdf) |
| **Panneau LED P3 (2121) 64x64 32S** | [Consulter le PDF](docs/datasheets/panneau-p3-64x64.pdf) |
| **Alimentation Mean Well S-50-5** | [Consulter le PDF](docs/datasheets/s-50-5.pdf) |
| **Breakout MicroSD Adafruit 4682** | [Consulter le PDF](docs/datasheets/adafruit-4682.pdf) |

## ⚙️ Architecture & Fonctionnement

Le projet s'articule autour de trois éléments principaux :

1. **Générateur de frames :** Permet de créer et d'exporter les animations/frames du personnage (Bilbon) destinées à être affichées sur la matrice LED 64x64.
2. **Backend Python (`ESP_Matrix.py`) :** C'est le cerveau du système. Il tourne en arrière-plan pour :
   * Récupérer les événements Twitch en temps réel.
   * Gérer la logique et les jauges du Tamagotchi (Santé, Énergie, Bonheur, Faim, Bières).
   * Envoyer l'état actuel à afficher vers l'ESP.
3. **Affichage (`Adafruit MatrixPortal S3`) :** Reçoit les commandes d'état envoyées par le script Python et se charge d'afficher les frames correspondantes (issues du générateur) sur le panneau LED `P3 64x64`.
