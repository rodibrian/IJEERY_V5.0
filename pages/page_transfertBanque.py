import customtkinter as ctk
from datetime import datetime
import psycopg2
from tkinter import messagebox 
import os
import json
import sys

# Ensure the parent directory is in the Python path for absolute imports
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
    
class DatabaseManager:
    def __init__(self):
        self.db_params = self._load_db_config()
        self.conn = None
        self.cursor = None

    def _load_db_config(self):
        """Loads database configuration from 'config.json'."""
        try:
            config_path = os.path.join(parent_dir, 'config.json')
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get('database')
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

    def connect(self):
        """Establishes a new database connection."""
        if self.db_params is None:
            print("Cannot connect: Database configuration is missing.")
            return False

        try:
            self.conn = psycopg2.connect(
                host=self.db_params['host'],
                user=self.db_params['user'],
                password=self.db_params['password'],
                database=self.db_params['database'],
                port=self.db_params['port'],
                client_encoding='UTF8'
            )
            self.cursor = self.conn.cursor()
            print("Connection to the database successful!")
            return True
        except psycopg2.OperationalError as e:
            print(f"Error connecting to the database: {e}")
            self.conn = None
            self.cursor = None
            return False
        except Exception as e:
            print(f"Unexpected error connecting to database: {e}")
            self.conn = None
            self.cursor = None
            return False

    def get_connection(self):
        """Returns the database connection if connected, otherwise attempts to connect."""
        if self.conn is None or self.conn.closed:
            if self.connect():
                return self.conn
            else:
                return None
        return self.conn
    
    def get_cursor(self):
        """Returns the database cursor if connected, otherwise attempts to connect."""
        if self.cursor is None or self.cursor.closed:
            if self.get_connection():
                self.cursor = self.conn.cursor()
            else:
                return None
        return self.cursor

    def close(self):
        """Closes the database connection."""
        if self.cursor:
            self.cursor.close()
        if self.conn:
            self.conn.close()

# Instantiate DatabaseManager
db_manager = DatabaseManager()


class PageTransfertBanque(ctk.CTkFrame): 
    def __init__(self, master, db_config=None):
        print(f"PageTransfertBanque.__init__ called with master={master}, db_config={db_config}")
        super().__init__(master)
        
        self.db_manager = db_manager
        self.conn = self.db_manager.get_connection()
        
        if self.conn is None:
            messagebox.showerror("Erreur de connexion", "Impossible de se connecter à la base de données.")
            self.is_connected = False
            return
        else:
            self.cursor = self.conn.cursor()
            self.is_connected = True
    
        self.current_caisse_solde = 0   
        self.banque_data = {}   
        self.create_widgets()
        self.after(100, self.load_initial_data)  

    def create_widgets(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=3)

        self.label_title = ctk.CTkLabel(self, text="Transfert Caisse vers Banque", font=("Arial", 20, "bold"))
        self.label_title.grid(row=0, column=0, columnspan=2, pady=20)

        self.label_caisse_solde = ctk.CTkLabel(self, text="Solde de caisse actuel : Chargement...", font=("Arial", 14, "bold"))
        self.label_caisse_solde.grid(row=1, column=0, columnspan=2, pady=10)

        self.label_banque = ctk.CTkLabel(self, text="Sélectionner la Banque :")
        self.label_banque.grid(row=2, column=0, padx=10, pady=10, sticky="w")

        self.banque_options = []
        self.selected_banque_name = ctk.StringVar(value="")
        self.selected_banque_id = None
        self.optionmenu_banque = ctk.CTkOptionMenu(self, variable=self.selected_banque_name,
                                                     values=self.banque_options,
                                                     command=self.on_banque_selected)
        self.optionmenu_banque.grid(row=2, column=1, padx=10, pady=10, sticky="ew")

        self.label_montant = ctk.CTkLabel(self, text="Montant du transfert :")
        self.label_montant.grid(row=3, column=0, padx=10, pady=10, sticky="w")
        self.entry_montant = ctk.CTkEntry(self, placeholder_text="Entrez le montant")
        self.entry_montant.grid(row=3, column=1, padx=10, pady=10, sticky="ew")

        self.button_transfert = ctk.CTkButton(self, text="Effectuer le Transfert", command=self.perform_transfert, fg_color="#28a745", hover_color="#218838")
        self.button_transfert.grid(row=4, column=0, columnspan=2, pady=20)

        self.label_status = ctk.CTkLabel(self, text="", text_color="green")
        self.label_status.grid(row=5, column=0, columnspan=2, pady=10)

    def load_initial_data(self):
        """Load initial data with proper error handling"""
        if not self.is_connected:
            return
        
        try:
            self.load_banques()
            self.load_caisse_balance()
        except Exception as e:
            self.show_status(f"Erreur lors du chargement initial: {e}", "red")
            print(f"Erreur détaillée: {e}")

    def load_caisse_balance(self):
        """Load cash balance using the class connection"""
        if not self.is_connected:
            return
        
        try:
            # CORRECTION: Changement de ILIKE en = pour la comparaison d'entiers
            # Si idtypeoperation est un INTEGER, utilisez = au lieu de ILIKE
            self.cursor.execute("""
                SELECT COALESCE(SUM(CASE WHEN idtypeoperation = 1 THEN mtpaye ELSE 0 END), 0) - 
                        COALESCE(SUM(CASE WHEN idtypeoperation = 2 THEN mtpaye ELSE 0 END), 0) 
                FROM (
                    SELECT idtypeoperation, mtpaye FROM tb_pmtfacture WHERE id_banque IS NULL
                    UNION ALL 
                    SELECT idtypeoperation, mtpaye FROM tb_pmtcom WHERE id_banque IS NULL
                    UNION ALL 
                    SELECT idtypeoperation, mtpaye FROM tb_encaissementbq WHERE id_banque IS NULL
                    UNION ALL 
                    SELECT idtypeoperation, mtpaye FROM tb_decaissementbq WHERE id_banque IS NULL
                    UNION ALL 
                    SELECT idtypeoperation, mtpaye FROM tb_avancepers WHERE id_banque IS NULL
                    UNION ALL 
                    SELECT idtypeoperation, mtpaye FROM tb_avancespecpers WHERE id_banque IS NULL
                    UNION ALL 
                    SELECT idtypeoperation, mtpaye FROM tb_pmtsalaire WHERE id_banque IS NULL
                    UNION ALL 
                    SELECT idtypeoperation, mtpaye FROM tb_transfertcaisse
                ) AS toutes_operations_caisse
            """) 
            
            result = self.cursor.fetchone()
            solde = result[0] if result and result[0] is not None else 0
            self.label_caisse_solde.configure(text=f"Solde de caisse actuel : {self.format_montant(solde)} Ar")
            self.current_caisse_solde = solde
            
        except psycopg2.Error as e:
            messagebox.showerror("Erreur de base de données", f"Erreur lors du chargement du solde de caisse: {e}")
            self.label_caisse_solde.configure(text="Solde de caisse actuel : Erreur")
            self.current_caisse_solde = 0

    def format_montant(self, valeur):
        """Format amount with proper French formatting"""
        return f"{valeur:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    def load_banques(self):
        """Load available banks from database"""
        if not self.is_connected:
            return
        
        try:
            self.cursor.execute("SELECT id_banque, nombanque FROM tb_banque ORDER BY nombanque;")
            banques = self.cursor.fetchall()

            self.banque_data = {name: id for id, name in banques}
            self.banque_options = list(self.banque_data.keys())
            
            if self.banque_options:
                self.optionmenu_banque.configure(values=self.banque_options)
                self.selected_banque_name.set(self.banque_options[0])
                self.on_banque_selected(self.banque_options[0])
            else:
                self.optionmenu_banque.configure(values=["Aucune banque trouvée"])
                self.selected_banque_name.set("Aucune banque trouvée")
                self.selected_banque_id = None

        except psycopg2.Error as e:
            self.show_status(f"Erreur lors du chargement des banques: {e}", "red")
            messagebox.showerror("Erreur de base de données", f"Impossible de charger les banques: {e}")

    def on_banque_selected(self, new_banque_name):
        """Handle bank selection"""
        if hasattr(self, 'banque_data') and self.banque_data:
            self.selected_banque_id = self.banque_data.get(new_banque_name)
        else:
            self.selected_banque_id = None

    def validate_input(self):
        """Validate user input before transfer"""
        montant_str = self.entry_montant.get().strip()
        selected_banque_name = self.selected_banque_name.get()

        if not montant_str:
            self.show_status("Veuillez entrer un montant.", "red")
            return None

        try:
            mtpaye = float(montant_str.replace(',', '.'))
            if mtpaye <= 0:
                self.show_status("Le montant doit être positif.", "red")
                return None
        except ValueError:
            self.show_status("Montant invalide. Veuillez entrer un nombre.", "red")
            return None

        if not self.selected_banque_id or selected_banque_name == "Aucune banque trouvée":
            self.show_status("Veuillez sélectionner une banque valide.", "red")
            return None

        if mtpaye > self.current_caisse_solde:
            self.show_status("Le montant à transférer dépasse le solde de caisse actuel.", "red")
            return None

        return mtpaye

    def perform_transfert(self):
        """Perform the bank transfer"""
        if not self.is_connected:
            self.show_status("Pas de connexion à la base de données.", "red")
            return
            
        mtpaye = self.validate_input()
        if mtpaye is None:
            return

        selected_banque_name = self.selected_banque_name.get()
        date_du_jour = datetime.now().strftime("%Y-%m-%d")
        reference_prefix = datetime.now().strftime("%Y%m%d%H%M%S")

        reference_caisse = f"TRA-CAISSE-VERS-BQ-{reference_prefix}"
        observation_caisse = f"TRANSFERT CAISSE VERS {selected_banque_name}"
        
        reference_banque = f"TRA-BQ-DE-CAISSE-{reference_prefix}"
        observation_banque = f"TRANSFERT BANQUE DE CAISSE"

        try:
            self.cursor.execute(
                "INSERT INTO tb_transfertcaisse (datepmt, refpmt, mtpaye, idtypeoperation, id_banque, observation, idmode) VALUES (%s, %s, %s, %s, %s, %s);",
                (date_du_jour, reference_caisse, mtpaye, "2", None, observation_caisse, "1") 
            )

            self.cursor.execute(
                "INSERT INTO tb_transfertbanque (datepmt, refpmt, mtpaye, idtypeoperation, id_banque, observation, idmode) VALUES (%s, %s, %s, %s, %s, %s);",
                (date_du_jour, reference_banque, mtpaye, "1", self.selected_banque_id, observation_banque, "1")
            )

            self.conn.commit()
            self.show_status("Transfert Caisse vers Banque effectué avec succès !", "green")
            self.entry_montant.delete(0, ctk.END)
            self.load_caisse_balance()
            
            if hasattr(self.master, 'event_generate'):
                self.master.after_idle(self.master.event_generate, "<<TransfertComplete>>")

        except psycopg2.Error as e:
            if self.conn:
                self.conn.rollback()
            error_msg = f"Erreur lors du transfert: {e}"
            self.show_status(error_msg, "red")
            messagebox.showerror("Erreur de base de données", error_msg)

    def show_status(self, message, color):
        """Show status message with auto-clear"""
        self.label_status.configure(text=message, text_color=color)
        self.after(5000, lambda: self.label_status.configure(text=""))

    def refresh_data(self):
        """Refresh all data (useful for external calls)"""
        self.load_banques()
        self.load_caisse_balance()

# Test code
if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")
    
    app = ctk.CTk()
    app.geometry("600x450")
    app.title("Transfert Caisse vers Banque")
    
    transfer_page = PageTransfertBanque(app)
    transfer_page.pack(fill="both", expand=True)
    
    app.mainloop()