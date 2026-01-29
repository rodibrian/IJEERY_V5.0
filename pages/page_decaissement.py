# page_decaissement.py
import customtkinter as ctk
from tkinter import messagebox
import psycopg2
from datetime import datetime
import json
import os
import sys

# Ensure the parent directory is in the Python path for absolute imports
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# Now, the absolute import will work
from pages.page_categorieCompte import PageCategorieCompte

class DatabaseManager:
    def __init__(self):
        self.db_params = self._load_db_config()

    def _load_db_config(self):
        """Loads database configuration from 'config.json'."""
        try:
            # Assurez-vous que le chemin vers config.json est correct
            config_path = os.path.join(parent_dir, 'config.json')
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config['database']
        except FileNotFoundError:
            print("Error: 'config.json' not found.")
            return None
        except KeyError:
            print("Error: 'database' key is missing in 'config.json'.")
            return None
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON in 'config.json': {e}")
            return None
        except UnicodeDecodeError as e:
            print(f"Error: Encoding problem in 'config.json': {e}")
            return None

    def get_connection(self):
        """Establishes a new database connection."""
        if self.db_params is None:
            print("Cannot connect: Database configuration is missing.")
            return None

        try:
            conn = psycopg2.connect(
                host=self.db_params['host'],
                user=self.db_params['user'],
                password=self.db_params['password'],
                database=self.db_params['database'],
                port=self.db_params['port']
            )
            print("Connection to the database successful!")
            return conn
        except psycopg2.OperationalError as e:
            print(f"Error connecting to the database: {e}")
            return None

class PageDecaissement(ctk.CTkToplevel):
    # Ajout du paramètre username (défaut à "Système" si non fourni)
    def __init__(self, master, username="Système"):
        super().__init__(master)
        self.title("Nouveau Décaissement")
        self.geometry("600x450")
        self.transient(master)
        self.grab_set()

        self.master_app = master
        self.current_user = username # Stockage du nom d'utilisateur réel
        self.categories = {} 

        self.db_manager = DatabaseManager()
        self.conn = self.db_manager.get_connection()

        if self.conn:
            self.cursor = self.conn.cursor()
            self.create_widgets()
            self.charger_categories()
        else:
            messagebox.showerror("Erreur", "Connexion échouée")
            self.destroy()
    def create_widgets(self):
        """Crée et positionne les widgets de l'interface utilisateur."""
        self.grid_columnconfigure((0, 1, 2), weight=1)
        for i in range(5):
            self.grid_rowconfigure(i, weight=1)

        ctk.CTkLabel(self, text="Catégorie:").grid(row=0, column=0, padx=10, pady=10, sticky='e')
        self.combo_categorie = ctk.CTkComboBox(self, width=250, values=[])
        self.combo_categorie.grid(row=0, column=1, padx=10, pady=10, sticky='ew')

        self.bouton_ajouter_categorie = ctk.CTkButton(self, text="+", width=40, command=self.ouvrir_fenetre_categorie)
        self.bouton_ajouter_categorie.grid(row=0, column=2, padx=5, pady=10, sticky='w')

        ctk.CTkLabel(self, text="Montant:").grid(row=1, column=0, padx=10, pady=10, sticky='e')
        self.entry_montant = ctk.CTkEntry(self, width=250)
        self.entry_montant.grid(row=1, column=1, columnspan=2, padx=10, pady=10, sticky='ew')

        ctk.CTkLabel(self, text="Description:").grid(row=2, column=0, padx=10, pady=10, sticky='e')
        self.entry_description = ctk.CTkEntry(self, width=250)
        self.entry_description.grid(row=2, column=1, columnspan=2, padx=10, pady=10, sticky='ew')

        self.bouton_enregistrer = ctk.CTkButton(self, text="Enregistrer", fg_color="green", hover_color="#006400", command=self.enregistrer)
        self.bouton_enregistrer.grid(row=4, column=1, pady=20, padx=(10, 5), sticky='e')

        self.bouton_annuler = ctk.CTkButton(self, text="Annuler", fg_color="red", hover_color="#8B0000", command=self.annuler)
        self.bouton_annuler.grid(row=4, column=2, pady=20, padx=(5, 10), sticky='w')
        
        self.lbl_user = ctk.CTkLabel(self, text=f"Opérateur : {self.current_user}", font=("Arial", 10))
        self.lbl_user.grid(row=5, column=0, columnspan=3, pady=5)

    def ouvrir_fenetre_categorie(self):
        """Ouvre la fenêtre de catégorie et gère le retour en toute sécurité."""
        try:
            category_window = PageCategorieCompte(self.master)
            # On attend que la fenêtre se ferme
            self.master.wait_window(category_window)
            
            # Vérification CRITIQUE : on vérifie si CETTE fenêtre existe encore
            # avant de tenter de mettre à jour le ComboBox
            if self.winfo_exists():
                self.charger_categories()
        except Exception as e:
            print(f"Erreur lors de la mise à jour : {e}")

    def generer_reference(self):
        """Génère une référence unique pour le décaissement."""
        now = datetime.now()
        return "DEC - " + now.strftime("%Y%m%d%H%M%S")

    def charger_categories(self):
        """Charge les catégories depuis la base de données et met à jour le combobox."""
        if not self.conn or not self.cursor:
            messagebox.showwarning("Avertissement", "Connexion à la base de données non disponible pour charger les catégories.")
            return

        try:
            self.cursor.execute("SELECT idcc, categoriecompte FROM tb_categoriecompte")
            self.categories = {}
            category_names = []
            for row in self.cursor.fetchall():
                self.categories[row[1]] = row[0] # Stocke le nom -> ID
                category_names.append(row[1])
            self.combo_categorie.configure(values=category_names)
            if category_names:
                self.combo_categorie.set(category_names[0])
            else:
                self.combo_categorie.set("")
        except psycopg2.Error as e:
            messagebox.showerror("Erreur SQL", f"Erreur lors du chargement des catégories : {e}")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur inattendue lors du chargement des catégories : {e}")

    def get_type_operation(self):
        """
        CORRECTION: Récupère l'ID numérique (idtypeoperation) du type d'opération 'DEC'
        depuis la base de données.
        """
        # Par défaut si la connexion ou la recherche échoue, on retourne None ou une valeur gérable.
        # Attention: si 'idtypeoperation' est un INT, retourner une string comme 'DEC' causera toujours une erreur.
        # Ici, on retourne None pour forcer une erreur explicite si l'ID n'est pas trouvé.
        if not self.conn or not self.cursor:
            return None 
        try:
            # Sélectionne idtypeoperation (l'ID entier)
            self.cursor.execute("SELECT idtypeoperation FROM tb_typeoperation WHERE LOWER(typeoperation) = 'dec'")
            result = self.cursor.fetchone()
            
            # Retourne l'ID numérique si trouvé, sinon None
            return result[0] if result else None
            
        except psycopg2.Error as e:
            messagebox.showwarning("Avertissement", f"Impossible de récupérer l'ID du type d'opération : {e}.")
            return None

    # Méthode enregistrer() corrigée pour page_decaissement.py

    # Méthode enregistrer() corrigée pour page_decaissement.py

    def enregistrer(self):
        """Enregistre le décaissement avec l'utilisateur connecté."""
        if not self.conn or not self.cursor:
            return

        try:
            # Vérification si le widget existe toujours (sécurité anti-crash)
            if not self.winfo_exists(): 
                return

            reference = self.generer_reference()
            categorie_nom = self.combo_categorie.get()
            idcc = self.categories.get(categorie_nom)
        
            mtpaye_str = self.entry_montant.get()
            observation = self.entry_description.get()
        
            if not idcc or not mtpaye_str or not observation:
                messagebox.showwarning("Attention", "Champs vides")
                return

            mtpaye = float(mtpaye_str)
            typeoperation_id = self.get_type_operation()
            datepmt = datetime.now()
        
            # DEBUG: Afficher le nom d'utilisateur actuel
            print(f"DEBUG: current_user = '{self.current_user}'")
        
            # CORRECTION: Récupérer l'ID numérique de l'utilisateur depuis la base
            # Note: Vérifier d'abord tous les utilisateurs disponibles
            self.cursor.execute("SELECT iduser, username FROM tb_users")
            all_users = self.cursor.fetchall()
            print(f"DEBUG: Utilisateurs dans la base: {all_users}")
        
            # Chercher l'utilisateur (insensible à la casse)
            self.cursor.execute(
                "SELECT iduser FROM tb_users WHERE LOWER(TRIM(username)) = LOWER(TRIM(%s))", 
                (self.current_user,)
            )
            result = self.cursor.fetchone()
        
            if result:
                iduser = result[0]  # ID numérique
                print(f"DEBUG: iduser trouvé = {iduser}")
            else:
                # L'utilisateur n'existe pas - utiliser l'ID 1 par défaut (admin/système)
                print(f"ATTENTION: Utilisateur '{self.current_user}' introuvable")
            
                # Essayer de récupérer l'ID 1 (utilisateur par défaut)
                self.cursor.execute("SELECT iduser FROM tb_users WHERE iduser = 1")
                default_user = self.cursor.fetchone()
            
                if default_user:
                    iduser = 1
                    print(f"DEBUG: Utilisation de l'utilisateur par défaut (ID=1)")
                else:
                    messagebox.showerror("Erreur", f"Aucun utilisateur trouvé dans la base de données")
                    return
            
            # INSERTION AVEC L'ID UTILISATEUR (pas le nom)
            query = """
            INSERT INTO tb_decaissement (refpmt, idcc, mtpaye, observation, idtypeoperation, datepmt, iduser)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
            print(f"DEBUG: Insertion avec iduser = {iduser}")
            self.cursor.execute(query, (reference, idcc, mtpaye, observation, typeoperation_id, datepmt, iduser))
        
            self.conn.commit()
            messagebox.showinfo("Succès", f"Enregistré par {self.current_user} (ID: {iduser})")
            self.destroy()
        
        except ValueError:
            messagebox.showerror("Erreur", "Le montant doit être un nombre valide")
            self.conn.rollback()
        except Exception as e:
            messagebox.showerror("Erreur SQL", str(e))
            print(f"DEBUG: Exception complète: {e}")
            self.conn.rollback()

    def annuler(self):
        """Ferme la fenêtre."""
        self.destroy()

    def __del__(self):
        """Assure que la connexion à la base de données est fermée lorsque l'objet est détruit."""
        if hasattr(self, 'conn') and self.conn:
            try:
                self.cursor.close()
            except:
                pass # Ignorer si le curseur est déjà fermé
            try:
                self.conn.close()
            except:
                pass # Ignorer si la connexion est déjà fermée
            print("Database connection closed.")


if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")

    root_for_test = ctk.CTk()
    root_for_test.withdraw()
    
    def open_decaissement_page_test():
        decaissement_page = PageDecaissement(root_for_test)
        root_for_test.wait_window(decaissement_page)

    open_decaissement_page_test()
    root_for_test.destroy()