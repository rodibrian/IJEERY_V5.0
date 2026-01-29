
# page_configDb.py - CORRECTION COMPLÈTE

import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import json
import psycopg2
from psycopg2 import OperationalError

class DatabaseConfig(ctk.CTkFrame):
    """Classe pour gérer la configuration de la base de données"""
    
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        
        self.config = {}
        self.configure(fg_color="#ecf0f1")
        
        # Créer l'interface AVANT de charger la config
        self.create_widgets()
        
        # Maintenant charger la config (après que les widgets existent)
        self.load_config()
    
    def create_widgets(self):
        """Crée les widgets de l'interface"""
        # Titre
        title_label = ctk.CTkLabel(
            self, 
            text="Configuration Base de Données",
            font=("Arial", 24, "bold"),
            text_color="#2c3e50"
        )
        title_label.pack(pady=20)
        
        # Frame principal
        main_frame = ctk.CTkFrame(self, fg_color="white", corner_radius=15)
        main_frame.pack(padx=50, pady=20, fill="both", expand=True)
        
        # Host
        host_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        host_frame.pack(pady=10, padx=20, fill="x")
        
        ctk.CTkLabel(
            host_frame, 
            text="Hôte:", 
            font=("Arial", 14),
            width=120,
            anchor="w"
        ).pack(side="left", padx=5)
        
        self.entry_host = ctk.CTkEntry(
            host_frame,
            placeholder_text="localhost",
            font=("Arial", 14),
            height=35
        )
        self.entry_host.pack(side="left", fill="x", expand=True, padx=5)
        
        # Port
        port_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        port_frame.pack(pady=10, padx=20, fill="x")
        
        ctk.CTkLabel(
            port_frame,
            text="Port:",
            font=("Arial", 14),
            width=120,
            anchor="w"
        ).pack(side="left", padx=5)
        
        self.entry_port = ctk.CTkEntry(
            port_frame,
            placeholder_text="5432",
            font=("Arial", 14),
            height=35
        )
        self.entry_port.pack(side="left", fill="x", expand=True, padx=5)
        
        # Database
        db_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        db_frame.pack(pady=10, padx=20, fill="x")
        
        ctk.CTkLabel(
            db_frame,
            text="Base de données:",
            font=("Arial", 14),
            width=120,
            anchor="w"
        ).pack(side="left", padx=5)
        
        self.entry_database = ctk.CTkEntry(
            db_frame,
            placeholder_text="nom_base",
            font=("Arial", 14),
            height=35
        )
        self.entry_database.pack(side="left", fill="x", expand=True, padx=5)
        
        # User
        user_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        user_frame.pack(pady=10, padx=20, fill="x")
        
        ctk.CTkLabel(
            user_frame,
            text="Utilisateur:",
            font=("Arial", 14),
            width=120,
            anchor="w"
        ).pack(side="left", padx=5)
        
        self.entry_user = ctk.CTkEntry(
            user_frame,
            placeholder_text="postgres",
            font=("Arial", 14),
            height=35
        )
        self.entry_user.pack(side="left", fill="x", expand=True, padx=5)
        
        # Password
        pwd_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        pwd_frame.pack(pady=10, padx=20, fill="x")
        
        ctk.CTkLabel(
            pwd_frame,
            text="Mot de passe:",
            font=("Arial", 14),
            width=120,
            anchor="w"
        ).pack(side="left", padx=5)
        
        self.entry_password = ctk.CTkEntry(
            pwd_frame,
            placeholder_text="••••••",
            font=("Arial", 14),
            show="•",
            height=35
        )
        self.entry_password.pack(side="left", fill="x", expand=True, padx=5)
        
        # Boutons
        button_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        button_frame.pack(pady=30, padx=20)
        
        self.btn_test = ctk.CTkButton(
            button_frame,
            text="Tester la connexion",
            font=("Arial", 14, "bold"),
            command=self.test_connection,
            fg_color="#3498db",
            hover_color="#2980b9",
            height=40,
            width=200
        )
        self.btn_test.pack(side="left", padx=10)
        
        self.btn_save = ctk.CTkButton(
            button_frame,
            text="Enregistrer",
            font=("Arial", 14, "bold"),
            command=self.save_config,
            fg_color="#27ae60",
            hover_color="#229954",
            height=40,
            width=200
        )
        self.btn_save.pack(side="left", padx=10)
        
        # Label de statut
        self.status_label = ctk.CTkLabel(
            main_frame,
            text="",
            font=("Arial", 12),
            text_color="#7f8c8d"
        )
        self.status_label.pack(pady=10)
    
    def load_config(self):
        """Charge la configuration depuis config.json"""
        try:
            with open('config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            self.config = config.get('database', {})
            
            # Charger les valeurs dans les champs
            self.entry_host.delete(0, tk.END)
            self.entry_host.insert(0, self.config.get('host', 'localhost'))
            
            self.entry_port.delete(0, tk.END)
            self.entry_port.insert(0, str(self.config.get('port', 5432)))
            
            self.entry_database.delete(0, tk.END)
            self.entry_database.insert(0, self.config.get('database', ''))
            
            self.entry_user.delete(0, tk.END)
            self.entry_user.insert(0, self.config.get('user', ''))
            
            self.entry_password.delete(0, tk.END)
            self.entry_password.insert(0, self.config.get('password', ''))
            
            self.status_label.configure(
                text="Configuration chargée avec succès",
                text_color="#27ae60"
            )
            
        except FileNotFoundError:
            print("Fichier config.json non trouvé. Utilisation des valeurs par défaut.")
            self.config = {
                'host': 'localhost',
                'port': 5432,
                'database': '',
                'user': '',
                'password': ''
            }
            self.status_label.configure(
                text="Aucune configuration trouvée",
                text_color="#e67e22"
            )
        except Exception as e:
            print(f"Erreur lors du chargement: {e}")
            self.status_label.configure(
                text=f"Erreur: {e}",
                text_color="#e74c3c"
            )
    
    def test_connection(self):
        """Teste la connexion à la base de données"""
        try:
            conn = psycopg2.connect(
                host=self.entry_host.get(),
                database=self.entry_database.get(),
                user=self.entry_user.get(),
                password=self.entry_password.get(),
                port=int(self.entry_port.get())
            )
            conn.close()
            
            self.status_label.configure(
                text="✓ Connexion réussie !",
                text_color="#27ae60"
            )
            messagebox.showinfo("Succès", "Connexion à la base de données réussie !")
            return True
            
        except Exception as e:
            self.status_label.configure(
                text=f"✗ Erreur: {str(e)[:50]}...",
                text_color="#e74c3c"
            )
            messagebox.showerror("Erreur", f"Échec de la connexion:\n{e}")
            return False
    
    def save_config(self):
        """Sauvegarde la configuration dans config.json"""
        try:
            # Lire la configuration existante
            try:
                with open('config.json', 'r', encoding='utf-8') as f:
                    config = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                config = {}
            
            # Mettre à jour la section database
            config['database'] = {
                'host': self.entry_host.get(),
                'port': int(self.entry_port.get()),
                'database': self.entry_database.get(),
                'user': self.entry_user.get(),
                'password': self.entry_password.get(),
                'client_encoding': 'UTF8'
            }
            
            # Sauvegarder
            with open('config.json', 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=4, ensure_ascii=False)
            
            self.config = config['database']
            self.status_label.configure(
                text="✓ Configuration enregistrée",
                text_color="#27ae60"
            )
            messagebox.showinfo("Succès", "Configuration sauvegardée avec succès!")
            return True
            
        except Exception as e:
            self.status_label.configure(
                text=f"✗ Erreur de sauvegarde",
                text_color="#e74c3c"
            )
            messagebox.showerror("Erreur", f"Erreur lors de la sauvegarde: {e}")
            return False
    
    def get_config(self):
        """Retourne la configuration actuelle"""
        return {
            'host': self.entry_host.get(),
            'port': int(self.entry_port.get()),
            'database': self.entry_database.get(),
            'user': self.entry_user.get(),
            'password': self.entry_password.get()
        }


# CORRECTION CRITIQUE: Ne PAS instancier au niveau module
# Cette ligne causait l'erreur car elle tentait de se connecter
# à la DB lors de l'import du module
# db_config = DatabaseConfig()  # ❌ SUPPRIMER CETTE LIGNE

# À la place, créer une fonction pour obtenir la config
def get_db_config():
    """Fonction utilitaire pour lire la config depuis le fichier"""
    try:
        with open('config.json', 'r', encoding='utf-8') as f:
            config = json.load(f)
        return config.get('database', {})
    except Exception as e:
        print(f"Erreur lors de la lecture de config.json: {e}")
        return {
            'host': 'localhost',
            'port': 5432,
            'database': '',
            'user': '',
            'password': ''
        }


# Pour la compatibilité avec le code existant
db_config = None  # Variable globale initialisée à None

def init_db_config():
    """Initialise la configuration de la DB"""
    global db_config
    db_config = get_db_config()
    return db_config