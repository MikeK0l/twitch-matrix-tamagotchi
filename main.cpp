#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <LittleFS.h>
#include <ESP32-HUB75-MatrixPanel-I2S-DMA.h>
#include <Adafruit_GFX.h>

// Fichier généré automatiquement par Generateur_Frame.py
#include "frames.h"

// ==========================================
//           CONFIGURATION WIFI
// ==========================================
String ssid = "";
String password = "";

WebServer server(80);

// ==========================================
//         CONFIGURATION MATRICE 64x64
// ==========================================
#define PANEL1_RES_X 64
#define PANEL1_RES_Y 64


MatrixPanel_I2S_DMA *dma_display1 = nullptr;

// ==========================================
//       GESTION DES ÉTATS D'ANIMATION
// ==========================================
enum EtatBilbon {
    IDLE,
    MANGER,
    BIERE,
    DORMIR,
    PIPE,
    IVRE,
    FOLLOW,
    SUB,
    MALADE,
    FATIGUE,
    HEUREUX,
    COLERE,
    NOEL,
    TRISTE
};

EtatBilbon etat_actuel = IDLE;
unsigned long dernier_changement_frame = 0;
unsigned long debut_action = 0;
int index_frame = 0;

const unsigned long DELAI_FRAME_MS = 150;     // Vitesse de l'animation (ms entre chaque frame)
const unsigned long DUREE_ACTION_MS = 5000;   // Durée d'affichage d'une action avant retour en IDLE (5s)

// ==========================================
//      LECTURE IDENTIFIANTS WIFI (LittleFS)
// ==========================================
bool chargerWifiDepuisFichier() {
    if (!LittleFS.begin(true)) {
        Serial.println("Erreur montage LittleFS");
        return false;
    }

    File file = LittleFS.open("/wifi.txt", "r");
    if (!file) {
        Serial.println("Erreur : impossible d'ouvrir /wifi.txt");
        return false;
    }

    if (file.available()) {
        ssid = file.readStringUntil('\n');
        ssid.trim(); // Enlève les espaces et retours chariot (\r) de Windows
    }
    if (file.available()) {
        password = file.readStringUntil('\n');
        password.trim();
    }

    file.close();
    Serial.println("Identifiants WiFi charges pour le reseau : " + ssid);
    return (ssid.length() > 0 && password.length() > 0);
}

// ==========================================
//    TRADUCTION LISIBLE DU STATUT WIFI
// ==========================================
const char* traduireStatutWifi(wl_status_t statut) {
    switch (statut) {
        case WL_IDLE_STATUS:     return "WL_IDLE_STATUS (en attente)";
        case WL_NO_SSID_AVAIL:   return "WL_NO_SSID_AVAIL (reseau introuvable)";
        case WL_SCAN_COMPLETED:  return "WL_SCAN_COMPLETED (scan termine)";
        case WL_CONNECTED:       return "WL_CONNECTED (connecte !)";
        case WL_CONNECT_FAILED:  return "WL_CONNECT_FAILED (echec / mot de passe incorrect ?)";
        case WL_CONNECTION_LOST: return "WL_CONNECTION_LOST (connexion perdue)";
        case WL_DISCONNECTED:    return "WL_DISCONNECTED (en cours / deconnecte)";
        default:                 return "STATUT INCONNU";
    }
}

// ==========================================
//         FONCTION D'AFFICHAGE 64x64
// ==========================================
void afficherFrame(const uint16_t* frame) {
    dma_display1->drawRGBBitmap(0, 0, frame, PANEL1_RES_X, PANEL1_RES_Y);
}

// ==========================================
//          ROUTES SERVEUR HTTP
// ==========================================
void handleReward() {
    if (server.hasArg("name")) {
        String reward = server.arg("name");
        Serial.println("Reward recu : " + reward);

        debut_action = millis();
        index_frame = 0;

            if      (reward == "Manger")   etat_actuel = MANGER;        // Action Viewer
            else if (reward == "Biere")    etat_actuel = BIERE;         // Action Viewer
            else if (reward == "Dormir")   etat_actuel = DORMIR;        // Action Viewer
            else if (reward == "Pipe")     etat_actuel = PIPE;          // Action Viewer
            else if (reward == "Ivre")     etat_actuel = IVRE;          // Action Automatique 
            else if (reward == "Follow")   etat_actuel = FOLLOW;        // PAS UTILISE POUR L'HEURE
            else if (reward == "Sub")      etat_actuel = SUB;           // Action Viewer
            else if (reward == "Malade")   etat_actuel = MALADE;        // Action Automatique 
            else if (reward == "Fatigue")  etat_actuel = FATIGUE;       // Action Automatique 
            else if (reward == "Heureux")  etat_actuel = HEUREUX;       // Action Automatique 
            else if (reward == "Colere")   etat_actuel = COLERE;        // Action Automatique 
            else if (reward == "Triste")   etat_actuel = TRISTE;        // Action Automatique 
            else if (reward == "Noel")     etat_actuel = NOEL;          // Action Vierwer Speciale          
            //else                           etat_actuel = IDLE;          // Action Automatique 

        server.send(200, "text/plain", "OK");
    } else {
        server.send(400, "text/plain", "Parametre 'name' manquant");
    }
}

void handleFollower() {
    if (server.hasArg("name")) {
        String user = server.arg("name");
        Serial.println("Follower recu : " + user);
        etat_actuel = FOLLOW;
        debut_action = millis();
        index_frame = 0;
        server.send(200, "text/plain", "OK");
    } else {
        server.send(400, "text/plain", "Parametre 'name' manquant");
    }
}

void handleSubscriber() {
    if (server.hasArg("name")) {
        String user = server.arg("name");
        Serial.println("Subscriber recu : " + user);
        etat_actuel = SUB;
        debut_action = millis();
        index_frame = 0;
        server.send(200, "text/plain", "OK");
    } else {
        server.send(400, "text/plain", "Parametre 'name' manquant");
    }
}

// ==========================================
//                 SETUP
// ==========================================
void setup() {
    Serial.begin(115200);

    // 1. Initialisation de la matrice HUB75 64x64
    HUB75_I2S_CFG mxconfig(PANEL1_RES_X, PANEL1_RES_Y, 1);

    // 1.1 Mapping Matrix Portal S3 !!!!!! ATTENTION A NE PAS MODIFIER  !!!!!!!
    mxconfig.gpio.r1 = 40;
    mxconfig.gpio.g1 = 42;
    mxconfig.gpio.b1 = 41;

    mxconfig.gpio.r2 = 37;
    mxconfig.gpio.g2 = 38;
    mxconfig.gpio.b2 = 39;

    mxconfig.gpio.a = 45;
    mxconfig.gpio.b = 36;
    mxconfig.gpio.c = 48;
    mxconfig.gpio.d = 35;
    mxconfig.gpio.e = 21;

    mxconfig.gpio.lat = 47;
    mxconfig.gpio.oe  = 14;
    mxconfig.gpio.clk = 2;
    dma_display1 = new MatrixPanel_I2S_DMA(mxconfig);
    // 1.2 Init + Lumunosité de 0 à 255
    dma_display1->begin();
    dma_display1->setBrightness8(255);

    // 2. Chargement des identifiants WiFi depuis /wifi.txt
    if (!chargerWifiDepuisFichier()) {
        Serial.println("Echec lecture WiFi, arret de la connexion.");
        return;
    }

    // 3. Connexion WiFi en DHCP avec diagnostic chaque seconde
    WiFi.mode(WIFI_STA);
    WiFi.begin(ssid.c_str(), password.c_str());

    Serial.println("\n--- Demarrage connexion WiFi ---");
    Serial.println("SSID lu : [" + ssid + "]");
    Serial.println("Longueur MDP lu : " + String(password.length()) + " caracteres");

    unsigned long debut_connexion = millis();
    int seconde = 0;

    while (WiFi.status() != WL_CONNECTED) {
        wl_status_t statut = WiFi.status();
        seconde = (millis() - debut_connexion) / 1000;

        Serial.printf("[%ds] Etat WiFi (%d) : %s\n", seconde, statut, traduireStatutWifi(statut));
        delay(1000);
    }

    Serial.println("--------------------------------");
    Serial.println("Connecte ! IP attribuee : " + WiFi.localIP().toString());
    Serial.println("Force du signal (RSSI) : " + String(WiFi.RSSI()) + " dBm");

    // 4. Démarrage du serveur HTTP (accepte GET et POST)
    server.on("/reward", handleReward);
    server.on("/follower", handleFollower);
    server.on("/subscriber", handleSubscriber);
    server.begin();
    Serial.println("Serveur HTTP pret.");
}

// ==========================================
//                  LOOP
// ==========================================
void loop() {
    // Ecoute en permanence les requêtes HTTP envoyées par Python ou le navigateur
    server.handleClient();

    unsigned long maintenant = millis();

    // Retour automatique à l'état IDLE après la durée de l'action (Desactiver pour  test )
    if (etat_actuel != IDLE && (maintenant - debut_action >= DUREE_ACTION_MS)) {
        etat_actuel = IDLE;
        index_frame = 0;
    }

    // Rafraîchissement non-bloquant des frames selon DELAI_FRAME_MS
    if (maintenant - dernier_changement_frame >= DELAI_FRAME_MS) {
        dernier_changement_frame = maintenant;

        switch (etat_actuel) {
            case IDLE:
                afficherFrame(anim_noel[index_frame]);
                index_frame = (index_frame + 1) % NB_FRAMES_NOEL;
                break;

            case BIERE:
                afficherFrame(anim_biere[index_frame]);
                index_frame = (index_frame + 1) % NB_FRAMES_BIERE;
                break;

            case MANGER:
                afficherFrame(anim_manger[index_frame]);
                index_frame = (index_frame + 1) % NB_FRAMES_MANGER;
                break;

            case DORMIR:
                afficherFrame(anim_dormir[index_frame]);
                index_frame = (index_frame + 1) % NB_FRAMES_DORMIR;
                break;

            case IVRE:
                afficherFrame(anim_ivre[index_frame]);
                index_frame = (index_frame + 1) % NB_FRAMES_IVRE;
                break;

            case SUB:
            //    afficherFrame(anim_sub[index_frame]);
            //    index_frame = (index_frame + 1) % NB_FRAMES_SUB;
            //    break;

            case FOLLOW:
            //    afficherFrame(anim_heureux[index_frame]);
            //    index_frame = (index_frame + 1) % NB_FRAMES_HEUREUX;
            //    break;

            case PIPE:
                afficherFrame(anim_pipe[index_frame]);
                index_frame = (index_frame + 1) % NB_FRAMES_PIPE;
                break;
            case MALADE:
            //    afficherFrame(anim_malade[index_frame]);
            //    index_frame = (index_frame + 1) % NB_FRAMES_MALADE;
            //    break;

            case FATIGUE:
            //   afficherFrame(anim_fatiguer[index_frame]);
            //    index_frame = (index_frame + 1) % NB_FRAMES_FATIGUER;
            //    break;

            case HEUREUX:
            //    afficherFrame(anim_heureux[index_frame]);
            //    index_frame = (index_frame + 1) % NB_FRAMES_HEUREUX;
            //    break;

            case COLERE:
                //afficherFrame(anim_colere[index_frame]);
                //index_frame = (index_frame + 1) % NB_FRAMES_COLERE;
                //break;

            case TRISTE:
                //afficherFrame(anim_triste[index_frame]);
                //index_frame = (index_frame + 1) % NB_FRAMES_TRISTE;
                //break;  
            
            default:
                afficherFrame(anim_noel[index_frame]);
                index_frame = (index_frame + 1) % NB_FRAMES_NOEL;
                break;
        }
    }
}