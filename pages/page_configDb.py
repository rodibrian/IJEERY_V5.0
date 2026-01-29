# page_configDb.py - Version corrigée avec chargement JSON initial
import customtkinter as ctk
from tkinter import messagebox
import psycopg2
import threading
import sys
import os
import json # Ajout de l'importation de json

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# --- Nouvelle fonction de connexion basée sur JSON pour l'initialisation ---
def connect_db_from_json():
    """Tente de se connecter à la base de données en utilisant 'config.json'."""
    try:
        with open('config.json') as f:
            config = json.load(f)
            db_config = config['database']
            
            # Tenter la connexion
            conn = psycopg2.connect(
                host=db_config.get('host', 'localhost'),
                user=db_config.get('user', 'postgres'),
                password=db_config.get('password', 'root'),
                database=db_config.get('database', 'efla_db'),
                port=db_config.get('port', 5432)
            )
            return conn, db_config
            
    except FileNotFoundError:
        messagebox.showerror("Erreur de configuration", "Fichier 'config.json' non trouvé.")
        return None, None
    except KeyError as e:
        messagebox.showerror("Erreur de configuration", f"Clé manquante dans 'config.json' : {e}")
        return None, None
    except psycopg2.Error as e:
        # L'erreur initiale que vous cherchiez à éviter s'affiche ici si le JSON est trouvé
        # mais la connexion échoue (ex: 'No route to host')
        messagebox.showerror("Erreur de Base de Données", f"Impossible de se connecter à la base de données via 'config.json' : {e}")
        return None, None
    except Exception as e:
        messagebox.showerror("Erreur", f"Erreur inattendue lors du chargement de la configuration : {e}")
        return None, None

# --- Configuration de base par défaut (si JSON n'est pas valide ou manquant) ---
DEFAULT_CONFIG = {
    'database': 'efla_db',
    'user': 'postgres',
    'password': 'root',
    'host': '127.0.0.1', # Changement de l'IP par défaut pour localhost
    'port': 5432
}

class DatabaseConfig:
    """Singleton pour gérer la configuration de base de données de manière centralisée"""
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(DatabaseConfig, cls).__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if not self._initialized:
            self._config = DEFAULT_CONFIG.copy() # Initialisation avec la config par défaut
            self._connection = None
            self._initialized = True
            self.load_config() # Tentative de charger la config depuis JSON
    
    def load_config(self):
        """Charge la configuration depuis la table tb_configdb APRÈS une première connexion réussie."""
        
        # 1. Tentative de connexion initiale via JSON (pour obtenir les paramètres)
        try:
            _, config_from_json = connect_db_from_json()
            
            if config_from_json:
                self._config = config_from_json
            else:
                 # Si le chargement JSON échoue, on garde la configuration par défaut
                self._config = DEFAULT_CONFIG.copy()

            # 2. Utiliser la configuration obtenue (via JSON ou défaut)
            # pour se connecter et lire/écrire la table tb_configdb
            
            # Tentative de connexion avec la configuration JSON/Défaut
            temp_conn = psycopg2.connect(**self._config)
            cursor = temp_conn.cursor()
            
            # Créer la table de configuration si elle n'existe pas
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tb_configdb (
                    id SERIAL PRIMARY KEY,
                    dbname VARCHAR(50),
                    username VARCHAR(50),
                    password VARCHAR(100),
                    host VARCHAR(100),
                    port INTEGER
                )
            """)
            temp_conn.commit()
            
            # Récupérer la configuration (prendre la première ligne)
            cursor.execute("SELECT dbname, username, password, host, port FROM tb_configdb LIMIT 1")
            result = cursor.fetchone()
            
            if result:
                # La configuration DB (table) prime si elle existe
                self._config = {
                    'database': result[0],
                    'user': result[1],
                    'password': result[2],
                    'host': result[3],
                    'port': result[4]
                }
            else:
                # Si la table est vide, insérer la configuration trouvée dans le JSON (ou défaut)
                cursor.execute("""
                    INSERT INTO tb_configdb (dbname, username, password, host, port)
                    VALUES (%s, %s, %s, %s, %s)
                """, (self._config['database'], self._config['user'], 
                     self._config['password'], self._config['host'], self._config['port']))
                temp_conn.commit()
                
            cursor.close()
            temp_conn.close()
            
        except psycopg2.Error as e:
            # Cette erreur de connexion n'empêche plus le démarrage mais affiche une erreur
            messagebox.showerror("Erreur de configuration", f"Impossible d'accéder à la table 'tb_configdb' avec les paramètres JSON/défaut. Le programme utilisera la configuration par défaut/JSON non testée : {e}")
            self._config = self._config.copy() # Conserver la dernière config obtenue (JSON ou défaut)
        except Exception as e:
            # Gestion d'autres erreurs potentielles (ex: int(port) invalide)
            messagebox.showerror("Erreur de configuration", f"Erreur inattendue pendant le chargement de la configuration: {e}")
            self._config = self._config.copy()

    # Le reste de la classe reste inchangé car il utilise self._config

    def get_connection(self):
        """Retourne une connexion à la base de données avec la configuration actuelle"""
        try:
            if self._connection is None or self._connection.closed:
                self._connection = psycopg2.connect(**self._config)
            return self._connection
        except psycopg2.Error as e:
            messagebox.showerror("Erreur de connexion", f"Impossible de se connecter à la base de données : {e}")
            return None
    
    def get_new_connection(self):
        """Retourne une nouvelle connexion à la base de données"""
        try:
            return psycopg2.connect(**self._config)
        except psycopg2.Error as e:
            messagebox.showerror("Erreur de connexion", f"Impossible de se connecter à la base de données : {e}")
            return None
    
    def refresh_config(self):
        """Recharge la configuration depuis la base de données"""
        if self._connection and not self._connection.closed:
            self._connection.close()
        self._connection = None
        self.load_config()
    
    def update_config(self, dbname, username, password, host, port):
        """Met à jour la configuration dans la base de données"""
        try:
            # Utiliser get_new_connection pour éviter les problèmes de threading
            temp_conn = self.get_new_connection()
            if temp_conn is None:
                messagebox.showerror("Erreur de mise à jour", "Impossible d'établir une connexion pour mettre à jour la configuration.")
                return False
                
            cursor = temp_conn.cursor()
            
            # Mettre à jour la première ligne de configuration
            cursor.execute("""
                UPDATE tb_configdb 
                SET dbname=%s, username=%s, password=%s, host=%s, port=%s 
                WHERE id = (SELECT id FROM tb_configdb LIMIT 1)
            """, (dbname, username, password, host, port))
            
            temp_conn.commit()
            cursor.close()
            temp_conn.close()
            
            # Recharger la configuration
            self.refresh_config()
            
            return True
        except psycopg2.Error as e:
            messagebox.showerror("Erreur de mise à jour", f"Impossible de mettre à jour la configuration : {e}")
            return False
    
    def get_config(self):
        """Retourne la configuration actuelle"""
        return self._config.copy()
    
    def close_connection(self):
        """Ferme la connexion actuelle"""
        if self._connection and not self._connection.closed:
            self._connection.close()

# Instance globale
db_config = DatabaseConfig()

# Le reste du fichier PageConfigDB est inchangé...
class PageConfigDB(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent)
        
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(expand=True, fill="both", padx=20, pady=20)

        title_label = ctk.CTkLabel(frame, text="Configuration de la Base de Données", font=("Arial", 24))
        title_label.grid(row=0, column=0, columnspan=2, pady=20, sticky="ew")

        # Champs de configuration
        self.label_host = ctk.CTkLabel(frame, text="Hôte :")
        self.label_host.grid(row=1, column=0, pady=5, padx=10, sticky="w")
        
        self.entry_host = ctk.CTkEntry(frame, width=300)
        self.entry_host.grid(row=1, column=1, pady=5, padx=10, sticky="ew")

        self.label_port = ctk.CTkLabel(frame, text="Port :")
        self.label_port.grid(row=2, column=0, pady=5, padx=10, sticky="w")
        
        self.entry_port = ctk.CTkEntry(frame, width=300)
        self.entry_port.grid(row=2, column=1, pady=5, padx=10, sticky="ew")

        self.label_database = ctk.CTkLabel(frame, text="Base de données :")
        self.label_database.grid(row=3, column=0, pady=5, padx=10, sticky="w")
        
        self.entry_database = ctk.CTkEntry(frame, width=300)
        self.entry_database.grid(row=3, column=1, pady=5, padx=10, sticky="ew")

        self.label_username = ctk.CTkLabel(frame, text="Nom d'utilisateur :")
        self.label_username.grid(row=4, column=0, pady=5, padx=10, sticky="w")
        
        self.entry_username = ctk.CTkEntry(frame, width=300)
        self.entry_username.grid(row=4, column=1, pady=5, padx=10, sticky="ew")

        self.label_password = ctk.CTkLabel(frame, text="Mot de passe :")
        self.label_password.grid(row=5, column=0, pady=5, padx=10, sticky="w")
        
        self.entry_password = ctk.CTkEntry(frame, width=300, show="*")
        self.entry_password.grid(row=5, column=1, pady=5, padx=10, sticky="ew")

        # Boutons
        self.btn_frame = ctk.CTkFrame(frame)
        self.btn_frame.grid(row=6, column=0, columnspan=2, pady=20)

        self.btn_load = ctk.CTkButton(self.btn_frame, text="Charger Config", 
                                     fg_color="#3498db", hover_color="#2980b9",
                                     command=self.load_config, width=120)
        self.btn_load.grid(row=0, column=0, padx=5)

        self.btn_test = ctk.CTkButton(self.btn_frame, text="Tester Connexion", 
                                     fg_color="#f39c12", hover_color="#e67e22",
                                     command=self.test_connection, width=120)
        self.btn_test.grid(row=0, column=1, padx=5)

        self.btn_save = ctk.CTkButton(self.btn_frame, text="Sauvegarder", 
                                     fg_color="#2ecc71", hover_color="#27ae60",
                                     command=self.save_config, width=120)
        self.btn_save.grid(row=0, column=2, padx=5)

        # Configuration de la grille
        frame.grid_columnconfigure(1, weight=1)
        
        # Charger la configuration actuelle
        self.load_config()

    def load_config(self):
        """Charge la configuration actuelle dans les champs"""
        try:
            config = db_config.get_config()
            
            self.entry_host.delete(0, ctk.END)
            self.entry_host.insert(0, config['host'])
            
            self.entry_port.delete(0, ctk.END)
            self.entry_port.insert(0, str(config['port']))
            
            self.entry_database.delete(0, ctk.END)
            self.entry_database.insert(0, config['database'])
            
            self.entry_username.delete(0, ctk.END)
            self.entry_username.insert(0, config['user'])
            
            self.entry_password.delete(0, ctk.END)
            self.entry_password.insert(0, config['password'])
            
            # Note : Suppression du message 'Succès' qui peut devenir ennuyeux si appelé souvent
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement : {e}")

    def test_connection(self):
        """Teste la connexion avec les paramètres actuels"""
        try:
            # Récupérer les valeurs des champs
            host = self.entry_host.get()
            port = self.entry_port.get()
            database = self.entry_database.get()
            username = self.entry_username.get()
            password = self.entry_password.get()
            
            # Validation des champs
            if not all([host, port, database, username, password]):
                messagebox.showwarning("Champs manquants", "Veuillez remplir tous les champs.")
                return
            
            # Tester la connexion
            test_conn = psycopg2.connect(
                host=host,
                port=int(port),
                database=database,
                user=username,
                password=password
            )
            test_conn.close()
            
            messagebox.showinfo("Succès", "Connexion réussie !")
            
        except ValueError:
            messagebox.showerror("Erreur", "Le port doit être un nombre.")
        except Exception as e:
            messagebox.showerror("Erreur de connexion", f"Impossible de se connecter : {e}")

    def save_config(self):
        """Sauvegarde la configuration"""
        try:
            # Récupérer les valeurs des champs
            host = self.entry_host.get()
            port = self.entry_port.get()
            database = self.entry_database.get()
            username = self.entry_username.get()
            password = self.entry_password.get()
            
            # Validation des champs
            if not all([host, port, database, username, password]):
                messagebox.showwarning("Champs manquants", "Veuillez remplir tous les champs.")
                return
            
            # Valider le port
            try:
                port = int(port)
            except ValueError:
                messagebox.showerror("Erreur", "Le port doit être un nombre.")
                return
            
            # Sauvegarder la configuration
            if db_config.update_config(database, username, password, host, port):
                messagebox.showinfo("Succès", "Configuration sauvegardée avec succès !\n"
                                   "Les autres fenêtres utiliseront automatiquement cette nouvelle configuration.")
            else:
                messagebox.showerror("Erreur", "Erreur lors de la sauvegarde.")
                
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de la sauvegarde : {e}")

if __name__ == '__main__':
    root = ctk.CTk()
    root.title("Configuration Base de Données")
    root.geometry("600x400")
    page = PageConfigDB(root)
    root.mainloop()