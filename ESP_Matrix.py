import os
import requests
from flask import Flask, request, redirect
import time
import threading
import random

# ==========================================================================================================================================
#                                                           VERSION 0.2
#   - Ajout des follower / subscrieber => OK
#   - Lancement du serveur au démarrage du programme => OK
#   - [CORRECTION] Ajout de la méthode add_reward() dans la classe player + sécurité si Bilbon n'est pas encore initialisé
#   - [CORRECTION] Incrémentation du compteur de bières (add_beer) lors du reward "Bière"
#   - [AJOUT] Scope channel:read:subscriptions + EventSub channel.subscribe & channel.subscription.message (inclut Prime)
#
#                                                           A FINALISER
#   - Gerer si serveur ne ce lance pas
#   - Gerer si reconnection serveur
#   - Voir si deux tache en parallèle
#   - Ajouter plus d'options
#   - Ajouter des action !action pour demander l'état de bilbon
#
#   Action possible de Bilbon :     Si dodo et que si on le reveille avant la fin, il devient grincheux
#                                   Si manger et que si on le derange avant la fin de son repas, il devient grincheux
#                                   Si bière et que on lui offre une autre brière il sera très heureux, mais sa jauge d'ivresse
#
# ===========================================================================================================================================

# --- Chargement des identifiants depuis data.txt ---
if os.path.exists(r"D:\MIKAEL\04_ ELECTRONIQUE\PYTHON\TUTO\data.txt"):
    with open(r"D:\MIKAEL\04_ ELECTRONIQUE\PYTHON\TUTO\data.txt", "r+") as file:
        # On vient mettre les données du fichier dans un tableau
        file_list_raw = file.readlines()
        # On vient supprimer les \n avec un strip
        file_list = [ligne.strip() for ligne in file_list_raw]
        # Ligne 0 : Client ID
        client_id = file_list[0]
        # Ligne 1 : Secret ID
        secret_id = file_list[1]
        # Ligne 2 : streamer_ID
        streamer_id = file_list[2]
        # Ligne 3 : token (non utilisé ici, récupéré via OAuth)
        # access_token = file_list[3]
        # Ligne 4 : Token ngrok
        ngrok_token = file_list[4]
else:
    print(" Le fichier n'existe pas ! ")

app = Flask(__name__)
secret = "MON_SECRET_EVENTSUB"

ESP_IP = "192.168.1.36"     # IP locale de ton ESP matrice LED
ESP_LAMP = "192.168.1.153"  # IP locale de ton ESP lampe

# Instance globale du Tamagotchi (initialisée dans tamagochi_loop)
Bilbon = None

# ==============================
#      VERIFICATION SERVEUR
#       NOK PAS FONCTIONNEL
# ==============================
def is_port_open(port):
    """Vérifie si un port local est déjà ouvert."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1)
    result = s.connect_ex(("127.0.0.1", port))
    s.close()
    return result == 0

# ==============================
#      LANCEMENT SERVEUR
#              OK
# ==============================
def ngrok_login(token):
    """Lance le tunnel ngrok sur le port 5000 et retourne l'URL publique."""
    from pyngrok import ngrok, conf
    conf.get_default().auth_token = token
    public_url = ngrok.connect(5000, "http")
    print("⌛ Connexion du serveur ......")
    return public_url.public_url

# ==============================
#         LOGIN TWITCH
# ==============================
@app.route("/")
def login():
    """Redirige l'utilisateur vers la page OAuth Twitch."""
    url = (
        "https://id.twitch.tv/oauth2/authorize"
        f"?client_id={client_id}"
        f"&redirect_uri={root_url}/callback"
        "&response_type=code"
        "&scope=channel:read:redemptions moderator:read:followers channel:read:subscriptions"
    )
    return redirect(url)

# ==============================
#    RECUPERATION DU TOKEN
# ==============================
def get_app_token():
    """Demande un token d'application Twitch (client_credentials)."""
    url = "https://id.twitch.tv/oauth2/token"
    params = {
        "client_id": client_id,
        "client_secret": secret_id,
        "grant_type": "client_credentials"
    }
    response = requests.post(url, params=params)
    data = response.json()
    return data["access_token"]

# ==============================
#      CREATION EVENTSUB
# ==============================
def create_eventsub():
    """Crée les abonnements EventSub Twitch (follow, sub/prime, réabonnements)."""
    print("🔥 create_eventsub START")
    app_token = get_app_token()
    url = "https://api.twitch.tv/helix/eventsub/subscriptions"
    headers = {
        "Client-ID": client_id,
        "Authorization": f"Bearer {app_token}",
        "Content-Type": "application/json",
    }

    subscriptions = [
        # Follow
        {
            "type": "channel.follow",
            "version": "2",
            "condition": {
                "broadcaster_user_id": streamer_id,
                "moderator_user_id": streamer_id
            },
            "transport": {
                "method": "webhook",
                "callback": f"{root_url}/webhook",
                "secret": secret
            }
        },
        # Nouveaux abonnements (inclut Prime)
        {
            "type": "channel.subscribe",
            "version": "1",
            "condition": {
                "broadcaster_user_id": streamer_id
            },
            "transport": {
                "method": "webhook",
                "callback": f"{root_url}/webhook",
                "secret": secret
            }
        },
        # Réabonnements avec message (inclut Prime)
        {
            "type": "channel.subscription.message",
            "version": "1",
            "condition": {
                "broadcaster_user_id": streamer_id
            },
            "transport": {
                "method": "webhook",
                "callback": f"{root_url}/webhook",
                "secret": secret
            }
        }
    ]

    for sub in subscriptions:
        response = requests.post(url, headers=headers, json=sub)
        print(f"📡 {sub['type']} -> STATUS: {response.status_code} | {response.text}")

# ------------------------------------------------
# Envoi au microcontrôleur écran twitch (ESP32)
# ------------------------------------------------
def send_reward_to_esp(reward):
    """Envoie le nom d'une action/reward à l'ESP32 matrice."""
    try:
        reward_request = requests.post(f"http://{ESP_IP}/reward", data={"name": reward})
        if reward_request.status_code == 200:
            print(f"✅ Commande '{reward}' envoyée à l'ESP")
        else:
            print(f"⚠️ ESP répondu {reward_request.status_code}")
    except Exception as e:
        print(f"❌ ESP injoignable : {e}")

def send_follower_to_esp(user):
    """Envoie le pseudo d'un nouveau follower à l'ESP32 matrice."""
    try:
        follower_request = requests.post(f"http://{ESP_IP}/follower", data={"name": user})
        if follower_request.status_code == 200:
            print(f"✅ Commande '{user}' envoyée à l'ESP")
        else:
            print(f"⚠️ ESP répondu {follower_request.status_code}")
    except Exception as e:
        print(f"❌ ESP injoignable : {e}")

def send_subscriber_to_esp(user):
    """Envoie le pseudo d'un nouvel abonné à l'ESP32 matrice."""
    try:
        subscriber_request = requests.post(f"http://{ESP_IP}/subscriber", data={"name": user})
        if subscriber_request.status_code == 200:
            print(f"✅ Commande '{user}' envoyée à l'ESP")
        else:
            print(f"⚠️ ESP répondu {subscriber_request.status_code}")
    except Exception as e:
        print(f"❌ ESP injoignable : {e}")

# ------------------------------------------------
# Envoi au microcontrôleur Lampe (ESP8266)
# ------------------------------------------------
def send_lamp(color):
    """Envoie une couleur à l'ESP lampe."""
    try:
        lamp_request = requests.post(f"http://{ESP_LAMP}/color", data={"color": color})
        if lamp_request.status_code == 200:
            print(f"✅ Commande '{color}' envoyée à l'ESP Lampe")
        else:
            print(f"⚠️ ESP répondu {lamp_request.status_code}")
    except Exception as e:
        print(f"❌ ESP injoignable : {e}")

# ==============================
#   CALLBACK (récupère token)
# ==============================
@app.route("/callback")
def callback():
    """Récupère le code OAuth Twitch, l'échange contre un access_token et lance EventSub."""
    print("🔥 CALLBACK HIT")
    global access_token
    code = request.args.get("code")
    token_url = "https://id.twitch.tv/oauth2/token"
    params = {
        "client_id": client_id,
        "client_secret": secret_id,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": f"{root_url}/callback"
    }
    response = requests.post(token_url, params=params)
    data = response.json()
    access_token = data["access_token"]
    print("✅ Token récupéré ")
    create_eventsub()
    return "Authentification réussie !"

# ==============================
#      WEBHOOK EVENTSUB
# ==============================
@app.route("/webhook", methods=["POST"])
def webhook():
    """Reçoit les événements Twitch EventSub (rewards, follow, sub/prime)."""
    data = request.json
    message_type = request.headers.get("Twitch-Eventsub-Message-Type")

    # Vérification initiale du webhook demandée par Twitch
    if message_type == "webhook_callback_verification":
        return data["challenge"]

    # Traitement des notifications réelles
    if message_type == "notification":
        sub_type = data["subscription"]["type"]
        event = data["event"]

        # --- REWARD (Points de chaîne) ---
        if sub_type == "channel.channel_points_custom_reward_redemption.add":
            # Sécurité : évite un crash si un reward arrive avant la création de Bilbon
            if Bilbon is None:
                print("⚠️ Bilbon n'est pas encore initialisé.")
                return "", 200

            user = event["user_name"]
            reward = event["reward"]["title"]
            cost = event["reward"]["cost"]

            # [CORRECTION] Fonctionne maintenant car add_reward() existe dans class player
            Bilbon.add_reward(reward)
            print(f"🎯 {user} a utilisé {cost} points pour {reward}")

            # 150 Points de Chaine #
            if reward == "Second petit dejeuner":
                Bilbon.add_eat(25, 5)                    # Ajout de +25 en Faim +5 en Bonheur
                send_reward_to_esp("Manger")
            # 200 Points de chaine #
            elif reward == "Pinte au Poney Fringeant":
                Bilbon.add_beer(1)                      # Ajout de +1 Bière        
                send_reward_to_esp("Biere")
            # 200 Points de chaine #
            elif reward == "Une bouffée de Vieux-Tobie":
                Bilbon.add_happiness(20)                # Ajout de +20 en Bonheur
                Bilbon.del_hunger(10)                   # Suppression de -10 en Faim
                Bilbon.del_energy(5)                    # Suppression de -5 en Energie
                send_reward_to_esp("Pipe")
            # 300 Points de chaine #
            elif reward == "Pain de Lembas":
                Bilbon.add_hunger(50)                   # Ajout de +50 en Faim
                Bilbon.del_happiness(5)                 # Suppression de -5 en Bonheur
                send_reward_to_esp("Manger")
            # 500 Points de chaine #
            elif reward == "Repos à Fondcombe":
                Bilbon.add_energy(40)                   # Ajout de +40 en Energie
                Bilbon.add_health(15)                   # Ajout de +15 en Santé
                Bilbon.del_hunger(15)                   # Suppression de -15 en Faim
                send_reward_to_esp("Dormir")
            # 500 Points de chaine 
            elif reward == "Ragoût d'Éowyn":
                resultat = Bilbon.risky_eat()
                if resultat == "succes":
                    send_reward_to_esp("Manger")
                else:
                    send_reward_to_esp("Malade")
            elif reward in ("blue", "white", "off", "green", "red"):
                send_lamp(reward)

        # --- SUB / RÉABONNEMENT (inclut Prime) ---
        elif sub_type in ("channel.subscribe", "channel.subscription.message"):
            user = event["user_name"]
            tier = event.get("tier", "1000")
            is_gift = event.get("is_gift", False)

            if is_gift:
                print(f"🎁 {user} a reçu un sub offert (Tier {tier})")
            elif sub_type == "channel.subscription.message":
                months = event.get("cumulative_months", 1)
                print(f"⭐ {user} s'est réabonné ({months} mois, Tier {tier})")
            else:
                print(f"⭐ {user} vient de s'abonner (Tier {tier} / peut être Prime)")

            # send_subscriber_to_esp(user)

        # --- FOLLOW ---
        elif sub_type == "channel.follow":
            user = event["user_name"]
            print(f"❤️ {user} vient de follow")
            # send_follower_to_esp(user)

        else:
            print("❌ Requete_inconnue")

    return "", 200

# ==============================
#      Lancement serveur
# ==============================
def run_server():
    """Démarre le serveur Flask sur le port 5000."""
    app.run(port=5000, debug=False, use_reloader=False)

# ==============================
#          Tamagotchi
# ==============================
class player:
    def __init__(self, name, health, energy, happiness, hunger):
        self.name = name
        self.health = health
        self.energy = energy
        self.happiness = happiness
        self.hunger = hunger
        self.nb_beer = 0
        # [CORRECTION] Liste pour stocker l'historique des rewards reçus
        self.rewards = []
        self.clamp_stats()
        print(f" Bonjour {self.name} tes jauges sont de {health}/{energy}/{happiness}/{hunger}")

    def clamp_stats(self):
        """Garde toutes les jauges entre 0 et 100."""
        self.health = max(0, min(100, self.health))
        self.energy = max(0, min(100, self.energy))
        self.happiness = max(0, min(100, self.happiness))
        self.hunger = max(0, min(100, self.hunger))

    # --- Getters ---
    def get_health(self):
        """Demande point de santé"""
        return self.health

    def get_energy(self):
        """Demande point d'energie"""
        return self.energy

    def get_happiness(self):
        """Demande point de bonheur"""
        return self.happiness

    def get_hunger(self):
        """Demande point de faim"""
        return self.hunger

    def get_nbbeer(self):
        """Demande nombre de bière"""
        return self.nb_beer

    # --- Setters / Actions ---
    def add_reward(self, reward):
        """[CORRECTION] Enregistre un reward dans l'historique de Bilbon."""
        self.rewards.append(reward)

    def post_beer(self, value):
        """Retire un certain nombre de bières du compteur (sans descendre sous 0)."""
        self.nb_beer = max(0, self.nb_beer - value)

    def add_beer(self, nb):
        """Ajoute une ou plusieurs bières et augmente le bonheur."""
        self.nb_beer += nb
        self.happiness += 15
        self.energy -= 10
        self.clamp_stats()

    def damage(self, pts_damage):
        """Diminue la santé de Bilbon."""
        self.health -= pts_damage
        self.clamp_stats()

    def add_eat(self, pts_hunger, pts_happiness):
        """Nourrit Bilbon et augmente son bonheur."""
        self.hunger += pts_hunger
        self.happiness += pts_happiness
        self.clamp_stats()

    def add_hunger(self, pts_hunger):
        self.hunger += pts_hunger
        self.clamp_stats()

    def del_hunger(self, pts_hunger):
        self.hunger -= pts_hunger
        self.clamp_stats()

    def add_energy(self, pts_energy):
        """Rend de l'énergie à Bilbon."""
        self.energy += pts_energy
        self.clamp_stats()

    def del_energy(self, pts_energy=5):
        """Retire de l'énergie à Bilbon."""
        self.energy -= pts_energy
        self.clamp_stats()

    def add_health(self, pts_health):
        self.health += pts_health
        self.clamp_stats()

    def add_happiness(self, value):
        self.happiness += value
        self.clamp_stats()

    def del_happiness(self, pts_happiness):
        self.happiness -= pts_happiness
        self.clamp_stats()

    def afk_happiness(self, pts_happiness=2):
        """Fait baisser le bonheur si personne n'interagit."""
        self.happiness -= pts_happiness
        self.clamp_stats()

    def risky_eat(self):
        """50% : +15 Faim | 50% : -20 Santé et -15 Bonheur."""
        if random.random() < 0.5:
            self.hunger += 15
            self.clamp_stats()
            print(f"😋 {self.name} a apprécié ! (+15 Faim)")
            return "succes"
        else:
            self.health -= 20
            self.happiness -= 15
            self.clamp_stats()
            print(f"🤢 {self.name} a fait une indigestion ! (-20 Santé, -15 Bonheur)")
            return "echec"

def tamagochi_loop():
    """Boucle principale de simulation de Bilbon (exécutée dans un thread séparé)."""
    global Bilbon
    Bilbon = player("Bilbon", 100, 100, 50, 50)
    while True:
        # Gestion de l'état "Ivre" si plus de 5 bières consommées
        counter_beer = Bilbon.get_nbbeer()
        if counter_beer > 5:
            Bilbon.post_beer(5)
            send_reward_to_esp("Ivre")

        print(
            f"Santé: {Bilbon.health}% | "
            f"Énergie: {Bilbon.energy}% | "
            f"Bonheur: {Bilbon.happiness}% | "
            f"Faim: {Bilbon.hunger}% | "
            f"Bières: {counter_beer}"
        )
        time.sleep(5)

# ==============================
#              RUN
# ==============================
if __name__ == "__main__":
    root_url = ngrok_login(ngrok_token)
    print("🌍 READY:", root_url)

    # Thread du serveur Flask
    flask_thread = threading.Thread(target=run_server, daemon=True)
    flask_thread.start()

    # Thread de la boucle Tamagotchi
    game_thread = threading.Thread(target=tamagochi_loop, daemon=True)
    game_thread.start()

    # Empêche le programme principal de se terminer
    while True:
        time.sleep(10)