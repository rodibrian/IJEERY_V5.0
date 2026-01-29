import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox
import psycopg2
from datetime import datetime, date
import pandas as pd
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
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

# Initialisation de la base de données
def initialize_database():
    """Initialise la connexion à la base de données et crée la table si nécessaire."""
    global db_manager
    
    try:
        conn = db_manager.get_connection()
        
        if conn is None:
            messagebox.showerror("Erreur de connexion", "Impossible de se connecter à la base de données.")
            return False
        
        cursor = db_manager.get_cursor()
        
        # Création de la table si elle n'existe pas
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tb_avanceprof (
                id SERIAL PRIMARY KEY,
                refpmt VARCHAR(50),
                idpers INT REFERENCES tb_personnel(id),
                mtpaye DOUBLE PRECISION,
                observation VARCHAR(120),
                datepmt TIMESTAMP,
                etat INT,
                idtypeoperation INT
            )
        """)
        conn.commit()
        return True
        
    except psycopg2.Error as err:
        messagebox.showerror("Erreur de connexion", f"Erreur : {err}")
        return False

def generer_reference():
    now = datetime.now()
    return now.strftime("AVQ-%Y%m%d%H%M%S%f")[:-3]

def generate_observation(nom_prof, prenom_prof):
    today = date.today().strftime("%d%m%Y")
    return f"AVQ - {nom_prof.upper()} {prenom_prof.capitalize()} - {today}"

def charger_personnel_pour_avance(filtre=""):
    try:
        cursor = db_manager.get_cursor()
        if cursor:
            cursor.execute("SELECT id, nom, prenom FROM tb_personnel ORDER BY nom")
            personnel = cursor.fetchall()
            liste_personnel = []
            for id_prof, nom, prenom in personnel:
                if filtre.lower() in nom.lower() or filtre.lower() in prenom.lower():
                    liste_personnel.append(f"{nom} {prenom} (ID: {id_prof})")
            return liste_personnel
    except Exception as e:
        print(f"Erreur lors du chargement des professeurs : {e}")
    return []

class PageAVQ(ctk.CTkFrame):
    def __init__(self, master=None):
        super().__init__(master)
        self.master = master
        self.id_prof_selectionne = None
        self.db_manager = db_manager
        self.create_widgets()
        self.charger_avances()

    def create_widgets(self):
        # Zone de saisie
        saisie_frame = ctk.CTkFrame(self, fg_color="transparent")
        saisie_frame.pack(pady=10, padx=10, fill="x")

        ctk.CTkLabel(saisie_frame, text="Rechercher Professeur:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        
        # Use ttk.Combobox for direct value passing in command and better integration
        self.liste_personnel_combo = ttk.Combobox(saisie_frame, values=charger_personnel_pour_avance(), width=40)
        self.liste_personnel_combo.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        self.liste_personnel_combo.bind("<<ComboboxSelected>>", self.selectionner_personnel_event)

        ctk.CTkLabel(saisie_frame, text="Montant Payé:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.montant_entry = ctk.CTkEntry(saisie_frame, width=150)
        self.montant_entry.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkButton(saisie_frame, text="Enregistrer", fg_color="#2ecc71", 
        hover_color="#27ae60", command=self.enregistrer_avance).grid(row=2, column=0, columnspan=2, pady=10)

        # Configuration du grid pour permettre l'expansion
        saisie_frame.grid_columnconfigure(1, weight=1)

        # Treeview for displaying advances
        tree_frame = ctk.CTkFrame(self, fg_color="transparent")
        tree_frame.pack(pady=10, padx=10, fill="both", expand=True)

        # Use ttk.Treeview as CTkTreeview doesn't exist
        self.treeview = ttk.Treeview(tree_frame, columns=("Date", "Référence", "Observation", "Montant", "ID", "Personnel"), show="headings")
        self.treeview.heading("Date", text="Date", anchor="w")
        self.treeview.heading("Référence", text="Référence", anchor="w")
        self.treeview.heading("Observation", text="Observation", anchor="w")
        self.treeview.heading("Montant", text="Montant", anchor="e")
        self.treeview.heading("ID", text="ID", anchor="w")
        self.treeview.heading("Personnel", text="Personnel", anchor="w")

        self.treeview.column("Date", width=150)
        self.treeview.column("Référence", width=120)
        self.treeview.column("Observation", width=200)
        self.treeview.column("Montant", width=80, anchor="e")
        self.treeview.column("ID", width=0, stretch=tk.NO) # Hide ID column
        self.treeview.column("Personnel", width=150)

        self.treeview.pack(fill="both", expand=True)

        # Frame pour les boutons
        buttons_frame = ctk.CTkFrame(tree_frame, fg_color="transparent")
        buttons_frame.pack(fill="x", pady=(5, 0))

        # Buttons for Modify and Cancel
        ctk.CTkButton(buttons_frame, text="Modifier", command=self.modifier_avance).pack(side="left", padx=5, pady=5)
        ctk.CTkButton(buttons_frame, text="Annuler", fg_color="#e74c3c",
        hover_color="#c0392b", command=self.annuler_avance).pack(side="left", padx=5, pady=5)
        ctk.CTkButton(buttons_frame, text="Exporter Excel", command=self.exporter_excel).pack(side="right", padx=5, pady=5)
        ctk.CTkButton(buttons_frame, text="Exporter PDF", command=self.exporter_pdf).pack(side="right", padx=5, pady=5)

    def selectionner_personnel_event(self, event):
        # This method is called by the ttk.Combobox event binding
        selection = self.liste_personnel_combo.get()
        self.selectionner_personnel(selection)

    def selectionner_personnel(self, selection):
        self.id_prof_selectionne = None
        if selection:
            try:
                self.id_prof_selectionne = int(selection.split('(ID: ')[1][:-1])
            except (IndexError, ValueError):
                messagebox.showerror("Erreur", "Format de personnel invalide.")

    def enregistrer_avance(self):
        if self.id_prof_selectionne is None:
            messagebox.showerror("Erreur", "Veuillez sélectionner un personnel.")
            return

        montant_str = self.montant_entry.get().replace(" ", "").replace(",", ".")
        try:
            montant_paye = float(montant_str)
            if montant_paye <= 0:
                messagebox.showerror("Erreur", "Le montant de l'avance doit être supérieur à zéro.")
                return
        except ValueError:
            messagebox.showerror("Erreur", "Montant invalide.")
            return

        try:
            conn = self.db_manager.get_connection()
            cursor = self.db_manager.get_cursor()

            if not conn or not cursor:
                messagebox.showerror("Erreur de connexion", "Impossible de se connecter à la base de données.")
                return

            cursor.execute("SELECT nom, prenom FROM tb_personnel WHERE id = %s", (self.id_prof_selectionne,))
            personnel = cursor.fetchone()
            if not personnel:
                messagebox.showerror("Erreur", "Personnel non trouvé.")
                return

            observation = generate_observation(personnel[0], personnel[1])
            reference = generer_reference()
            date_paiement = datetime.now()
            type_operation = "2"

            cursor.execute("""
                INSERT INTO tb_avancepers (refpmt, idpers, mtpaye, observation, datepmt, idtypeoperation)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (reference, self.id_prof_selectionne, montant_paye, observation, date_paiement, type_operation))
            conn.commit()
            messagebox.showinfo("Succès", "Avance enregistrée avec succès !")
            self.rafraichir_treeview()
            self.montant_entry.delete(0, ctk.END)
            self.liste_personnel_combo.set("")
            self.id_prof_selectionne = None
        except psycopg2.Error as e:
            conn.rollback()
            messagebox.showerror("Erreur", f"Erreur lors de l'enregistrement : {e}")

    def modifier_avance(self):
        selection = self.treeview.selection()
        if not selection:
            messagebox.showerror("Erreur", "Veuillez sélectionner une avance à modifier.")
            return

        avance_id = self.treeview.item(selection[0])['values'][4]

        try:
            conn = self.db_manager.get_connection()
            cursor = self.db_manager.get_cursor()
            if not conn or not cursor:
                messagebox.showerror("Erreur de connexion", "Impossible de se connecter à la base de données.")
                return

            cursor.execute("SELECT idpers, mtpaye, observation FROM tb_avancepers WHERE id = %s", (avance_id,))
            avance_actuelle = cursor.fetchone()
            if not avance_actuelle:
                messagebox.showerror("Erreur", "Impossible de récupérer les détails de l'avance.")
                return

            fenetre_modification = ctk.CTkToplevel(self)
            fenetre_modification.title("Modifier l'avance")
            fenetre_modification.geometry("400x200")

            cursor.execute("SELECT nom, prenom FROM tb_personnel WHERE id = %s", (avance_actuelle[0],))
            personnel = cursor.fetchone()
            nom_professeur = f"{personnel[0]} {personnel[1]}" if personnel else "Inconnu"

            ctk.CTkLabel(fenetre_modification, text="Personnel:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
            ctk.CTkLabel(fenetre_modification, text=nom_professeur).grid(row=0, column=1, padx=5, pady=5, sticky="w")

            ctk.CTkLabel(fenetre_modification, text="Nouveau Montant:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
            nouveau_montant_entry = ctk.CTkEntry(fenetre_modification)
            nouveau_montant_entry.insert(0, str(avance_actuelle[1]))
            nouveau_montant_entry.grid(row=1, column=1, padx=5, pady=5)

            ctk.CTkLabel(fenetre_modification, text="Nouvelle Observation:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
            nouvelle_observation_entry = ctk.CTkEntry(fenetre_modification)
            nouvelle_observation_entry.insert(0, avance_actuelle[2])
            nouvelle_observation_entry.grid(row=2, column=1, padx=5, pady=5)

            def valider_modification():
                nouveau_montant_str = nouveau_montant_entry.get().replace(" ", "").replace(",", ".")
                try:
                    nouveau_montant = float(nouveau_montant_str)
                    if nouveau_montant <= 0:
                        messagebox.showerror("Erreur", "Le montant doit être supérieur à zéro.")
                        return
                except ValueError:
                    messagebox.showerror("Erreur", "Montant invalide.")
                    return

                nouvelle_observation = nouvelle_observation_entry.get()

                try:
                    cursor.execute("""
                        UPDATE tb_avancepers
                        SET mtpaye = %s, observation = %s
                        WHERE id = %s
                    """, (nouveau_montant, nouvelle_observation, avance_id))
                    conn.commit()
                    messagebox.showinfo("Succès", "Avance modifiée avec succès !")
                    self.rafraichir_treeview()
                    fenetre_modification.destroy()
                except psycopg2.Error as e:
                    conn.rollback()
                    messagebox.showerror("Erreur", f"Erreur lors de la modification : {e}")

            ctk.CTkButton(fenetre_modification, text="Enregistrer les modifications", 
                         command=valider_modification).grid(row=3, column=0, columnspan=2, pady=10)
                         
        except psycopg2.Error as e:
            messagebox.showerror("Erreur", f"Erreur lors de la récupération des données : {e}")

    def annuler_avance(self):
        selection = self.treeview.selection()
        if not selection:
            messagebox.showerror("Erreur", "Veuillez sélectionner une avance à annuler.")
            return

        avance_id = self.treeview.item(selection[0])['values'][4]

        if messagebox.askyesno("Confirmation", "Êtes-vous sûr de vouloir annuler cette avance ?"):
            try:
                conn = self.db_manager.get_connection()
                cursor = self.db_manager.get_cursor()
                if not conn or not cursor:
                    messagebox.showerror("Erreur de connexion", "Impossible de se connecter à la base de données.")
                    return
                cursor.execute("DELETE FROM tb_avancepers WHERE id = %s", (avance_id,))
                conn.commit()
                messagebox.showinfo("Succès", "Avance annulée avec succès !")
                self.rafraichir_treeview()
            except psycopg2.Error as e:
                conn.rollback()
                messagebox.showerror("Erreur", f"Erreur lors de l'annulation : {e}")

    def rafraichir_treeview(self):
        for item in self.treeview.get_children():
            self.treeview.delete(item)
        self.charger_avances()

    def charger_avances(self):
        try:
            cursor = self.db_manager.get_cursor()
            if not cursor:
                return

            cursor.execute("""
                SELECT a.datepmt, a.refpmt, a.observation, a.mtpaye, a.id, p.nom, p.prenom
                FROM tb_avancepers a
                JOIN tb_personnel p ON a.idpers = p.id
                WHERE a.mtpaye > 0
                ORDER BY a.datepmt DESC
            """)
            avances = cursor.fetchall()
            for date_pmt, reference, observation, montant, id_avance, nom_prof, prenom_prof in avances:
                self.treeview.insert("", "end", values=(
                    date_pmt.strftime("%Y-%m-%d %H:%M:%S"), 
                    reference, 
                    observation, 
                    f"{montant:.2f}", 
                    id_avance, 
                    f"{nom_prof} {prenom_prof}"
                ))
        except psycopg2.Error as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement des avances : {e}")

    def exporter_excel(self):
        try:
            cursor = self.db_manager.get_cursor()
            if not cursor:
                return
            cursor.execute("""
                SELECT p.nom, p.prenom, a.reference, a.mtpaye, a.datepmt, a.observation
                FROM tb_avancepers a
                JOIN tb_personnel p ON p.id = a.idpers
                WHERE a.mtpaye > 0
                ORDER BY a.datepmt ASC
            """)
            results = cursor.fetchall()
            if not results:
                messagebox.showinfo("Info", "Aucune donnée à exporter.")
                return
                
            df = pd.DataFrame(results, columns=["Nom", "Prénom", "Référence", "Montant", "Date", "Observation"])
            df.to_excel("avances_personnel.xlsx", index=False)
            messagebox.showinfo("Exportation", "Exportation Excel réussie !")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de l'exportation Excel : {e}")

    def exporter_pdf(self):
        try:
            cursor = self.db_manager.get_cursor()
            if not cursor:
                return
            cursor.execute("""
                SELECT p.nom, p.prenom, a.reference, a.mtpaye, a.datepmt, a.observation
                FROM tb_avancepers a
                JOIN tb_personnel p ON p.id = a.idpers
                WHERE a.mtpaye > 0
                ORDER BY a.datepmt ASC
            """)
            data = cursor.fetchall()

            if not data:
                messagebox.showinfo("Info", "Aucune avance à exporter.")
                return

            pdf = canvas.Canvas("avances_personnel.pdf", pagesize=letter)
            pdf.setFont("Helvetica", 10)
            pdf.drawString(50, 750, "Liste des Avances des Personnel")
            y = 730
            for nom, prenom, reference, montant, date_pmt, observation in data:
                line = f"{date_pmt.strftime('%Y-%m-%d %H:%M:%S')} | Réf: {reference} | Prof: {nom} {prenom} | Montant: {montant:.2f} | Obs: {observation}"
                pdf.drawString(50, y, line)
                y -= 15
                if y < 50:
                    pdf.showPage()
                    pdf.setFont("Helvetica", 10)
                    y = 750
            pdf.save()
            messagebox.showinfo("Exportation", "Exportation PDF réussie !")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de l'exportation PDF : {e}")

def main():
    # Initialiser la base de données
    if not initialize_database():
        return
    
    ctk.set_appearance_mode("System")  # Modes: "System" (default), "Dark", "Light"
    ctk.set_default_color_theme("blue")  # Themes: "blue" (default), "green", "dark-blue"

    app = ctk.CTk()
    app.title("Gestion des Avances 15e Personnel")
    app.geometry("800x600")

    page_avq = PageAVQ(master=app)
    page_avq.pack(fill="both", expand=True)

    app.mainloop()
    
    # Fermer la connexion à la base de données
    db_manager.close()

if __name__ == "__main__":
    main()