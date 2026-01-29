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

from pages.page_categorieCompte import PageCategorieCompte

class DatabaseManager:
    def __init__(self):
        self.db_params = self._load_db_config()

    def _load_db_config(self):
        """Loads database configuration from 'config.json'."""
        try:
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


class PageEncaissementBq(ctk.CTkToplevel):
    # Ajout du paramètre username (défaut à "Système" si non fourni)
    def __init__(self, master, username="Système", bank_id=None):
        super().__init__(master)
        self.title("Nouvel Encaissement Bancaire")
        self.geometry("600x450")
        self.transient(master)
        self.grab_set()

        self.master_app = master
        self.current_user = username  # Stockage du nom d'utilisateur réel
        self.bank_id = bank_id  # Store the passed bank_id
        self.categories = {}  # Dictionnaire NOM -> ID

        # Use the DatabaseManager class to handle connections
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
        for i in range(6):  # Ajusté pour inclure le label utilisateur
            self.grid_rowconfigure(i, weight=1)

        # Labels et Entrées
        ctk.CTkLabel(self, text="Catégorie:").grid(row=0, column=0, padx=10, pady=10, sticky='e')
        self.combo_categorie = ctk.CTkComboBox(self, width=250, values=[])
        self.combo_categorie.grid(row=0, column=1, padx=10, pady=10, sticky='ew')

        # Bouton "+" pour ouvrir la fenêtre catégorie
        self.bouton_ajouter_categorie = ctk.CTkButton(self, text="+", width=40, command=self.ouvrir_fenetre_categorie)
        self.bouton_ajouter_categorie.grid(row=0, column=2, padx=5, pady=10, sticky='w')

        ctk.CTkLabel(self, text="Montant:").grid(row=1, column=0, padx=10, pady=10, sticky='e')
        self.entry_montant = ctk.CTkEntry(self, width=250)
        self.entry_montant.grid(row=1, column=1, columnspan=2, padx=10, pady=10, sticky='ew')

        ctk.CTkLabel(self, text="Description:").grid(row=2, column=0, padx=10, pady=10, sticky='e')
        self.entry_description = ctk.CTkEntry(self, width=250)
        self.entry_description.grid(row=2, column=1, columnspan=2, padx=10, pady=10, sticky='ew')

        # Display selected bank
        bank_name = self.get_bank_name_from_id()
        ctk.CTkLabel(self, text=f"Banque sélectionnée: {bank_name}", font=("Arial", 11, "bold")).grid(
            row=3, column=0, columnspan=3, padx=10, pady=5, sticky='ew'
        )

        # Boutons principaux
        self.bouton_enregistrer = ctk.CTkButton(self, text="Enregistrer", fg_color="green", hover_color="#006400", command=self.enregistrer)
        self.bouton_enregistrer.grid(row=4, column=1, pady=20, padx=(10, 5), sticky='e')

        self.bouton_annuler = ctk.CTkButton(self, text="Annuler", fg_color="red", hover_color="#8B0000", command=self.annuler)
        self.bouton_annuler.grid(row=4, column=2, pady=20, padx=(5, 10), sticky='w')
        
        # Label utilisateur
        self.lbl_user = ctk.CTkLabel(self, text=f"Opérateur : {self.current_user}", font=("Arial", 10))
        self.lbl_user.grid(row=5, column=0, columnspan=3, pady=5)

    def get_bank_name_from_id(self):
        """Retrieves the bank name based on self.bank_id."""
        if not self.conn or not self.cursor or self.bank_id is None:
            return "Non spécifiée"
        try:
            self.cursor.execute("SELECT nombanque FROM tb_banque WHERE id_banque = %s", (self.bank_id,))
            result = self.cursor.fetchone()
            return result[0] if result else "Inconnue"
        except psycopg2.Error as e:
            messagebox.showwarning("Erreur BD", f"Impossible de récupérer le nom de la banque: {e}")
            return "Erreur"

    def ouvrir_fenetre_categorie(self):
        """Ouvre la fenêtre de catégorie et gère le retour en toute sécurité."""
        try:
            category_window = PageCategorieCompte(self.master)
            self.master.wait_window(category_window)
            
            if self.winfo_exists():
                self.charger_categories()
        except Exception as e:
            print(f"Erreur lors de la mise à jour : {e}")

    def generer_reference(self):
        """Génère une référence unique pour l'encaissement."""
        now = datetime.now()
        return "ENC - " + now.strftime("%Y%m%d%H%M%S")

    def charger_categories(self):
        """Charge les catégories depuis la base de données et met à jour le combobox."""
        if not self.conn or not self.cursor:
            messagebox.showwarning("Avertissement", "Connexion à la base de données non disponible pour charger les catégories.")
            return

        try:
            self.cursor.execute("SELECT idcc, categoriecompte FROM tb_categoriecompte")
            self.categories = {}  # Réinitialiser le dictionnaire NOM -> ID
            category_names = []
            for row in self.cursor.fetchall():
                # row[0] = idcc (INTEGER)
                # row[1] = categoriecompte (STRING)
                self.categories[row[1]] = row[0]  # Stocke le NOM -> ID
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
        CORRECTION: Récupère l'ID numérique (idtypeoperation) du type d'opération 'ENC'
        depuis la base de données.
        """
        if not self.conn or not self.cursor:
            return None
        try:
            # Sélectionne idtypeoperation (l'ID entier) pour le type 'ENC' (Encaissement)
            self.cursor.execute("SELECT idtypeoperation FROM tb_typeoperation WHERE LOWER(typeoperation) = 'enc' OR idtypeoperation = 1")
            result = self.cursor.fetchone()
            
            return result[0] if result else None
            
        except psycopg2.Error as e:
            messagebox.showwarning("Avertissement", f"Impossible de récupérer l'ID du type d'opération : {e}.")
            return None

    def enregistrer(self):
        """Enregistre l'encaissement bancaire avec l'utilisateur connecté."""
        if not self.conn or not self.cursor:
            return

        if self.bank_id is None:
            messagebox.showerror("Erreur", "Aucune banque sélectionnée. Impossible d'enregistrer l'encaissement.")
            return

        try:
            if not self.winfo_exists():
                return

            reference = self.generer_reference()
            categorie_nom = self.combo_categorie.get()
            
            # CORRECTION 1: Récupérer l'ID de la catégorie (pas le nom)
            idcc = self.categories.get(categorie_nom)
            
            mtpaye_str = self.entry_montant.get()
            observation = self.entry_description.get()
            
            if not idcc or not mtpaye_str or not observation:
                messagebox.showwarning("Attention", "Tous les champs sont obligatoires")
                return

            try:
                mtpaye = float(mtpaye_str)
            except ValueError:
                messagebox.showwarning("Format invalide", "Veuillez entrer un nombre valide pour le montant.")
                return

            typeoperation_id = self.get_type_operation()
            datepmt = datetime.now()
            
            # DEBUG: Afficher le nom d'utilisateur actuel
            print(f"DEBUG: current_user = '{self.current_user}'")
            
            # CORRECTION 2: Récupérer l'ID numérique de l'utilisateur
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
                iduser = result[0]
                print(f"DEBUG: iduser trouvé = {iduser}")
            else:
                print(f"ATTENTION: Utilisateur '{self.current_user}' introuvable")
                
                # Utiliser l'utilisateur par défaut (ID=1)
                self.cursor.execute("SELECT iduser FROM tb_users WHERE iduser = 1")
                default_user = self.cursor.fetchone()
                
                if default_user:
                    iduser = 1
                    print(f"DEBUG: Utilisation de l'utilisateur par défaut (ID=1)")
                else:
                    messagebox.showerror("Erreur", "Aucun utilisateur trouvé dans la base de données")
                    return
                
            # INSERTION AVEC LES BONNES VALEURS (ID numériques)
            query = """
                INSERT INTO tb_encaissementbq (refpmt, idcc, mtpaye, observation, idtypeoperation, id_banque, datepmt, iduser)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """
            print(f"DEBUG: Insertion avec iduser={iduser}, idcc={idcc}")
            
            # IMPORTANT: Utiliser idcc (l'ID INTEGER) et non categorie_nom (STRING)
            self.cursor.execute(query, (
                reference, 
                idcc,  # <-- ID de la catégorie (INTEGER)
                mtpaye, 
                observation, 
                typeoperation_id, 
                self.bank_id,  # <-- ID de la banque (INTEGER)
                datepmt,
                iduser  # <-- ID de l'utilisateur (INTEGER)
            ))
            
            self.conn.commit()
            messagebox.showinfo("Succès", f"Encaissement bancaire enregistré par {self.current_user} (ID: {iduser})")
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
                pass
            try:
                self.conn.close()
            except:
                pass
            print("Database connection closed.")


if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")

    root_for_test = ctk.CTk()
    root_for_test.withdraw()
    
    def open_encaissement_page_test():
        encaissement_page = PageEncaissementBq(root_for_test, username="TestUser", bank_id=1)
        root_for_test.wait_window(encaissement_page)

    open_encaissement_page_test()
    root_for_test.destroy()