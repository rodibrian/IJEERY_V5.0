import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkcalendar import DateEntry
from datetime import datetime
import psycopg2
import subprocess
import sys
import os
import json

# Importations spécifiques pour le PDF
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER, TA_LEFT

# Ensure the parent directory is in the Python path for absolute imports
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from pages.page_absenceMiseAjour import PageAbsenceMJ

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
                port=self.db_params['port']
            )
            self.cursor = self.conn.cursor()
            print("Connection to the database successful!")
            return True
        except psycopg2.OperationalError as e:
            print(f"Error connecting to the database: {e}")
            self.conn = None
            self.cursor = None
            return False

    def get_connection(self):
        """Returns the database connection and cursor."""
        if self.conn is None or self.conn.closed:
            if self.connect():
                return self.conn, self.cursor
            else:
                return None, None
        return self.conn, self.cursor


class PageAbsence(ctk.CTkFrame):
    """Classe principale qui hérite de CTkFrame pour l'intégration dans app_main"""
    
    def __init__(self, master, db_conn=None, session_data=None):
        super().__init__(master)
        
        self.db_manager = DatabaseManager()
        self.conn, self.cursor = self.db_manager.get_connection()

        if self.conn is None or self.cursor is None:
            messagebox.showerror("Erreur de connexion", 
                               "Impossible de se connecter à la base de données. Veuillez vérifier la configuration.")
            self.show_error_message()
            return

        # Charger les informations de la société
        self.info_societe = self.get_info_societe()

        # Initialize widgets after successful connection
        self.create_widgets()

    def get_info_societe(self):
        """Récupère les informations de la société depuis la base de données."""
        try:
            self.cursor.execute("""
                SELECT nomsociete, adressesociete, villesociete, contactsociete
                FROM tb_infosociete
                LIMIT 1
            """)
            result = self.cursor.fetchone()
            if result:
                return {
                    'nom': result[0] or '',
                    'adresse': result[1] or '',
                    'ville': result[2] or '',
                    'contact': result[3] or ''
                }
            else:
                return {
                    'nom': 'Société',
                    'adresse': '',
                    'ville': '',
                    'contact': ''
                }
        except Exception as e:
            print(f"Erreur lors de la récupération des infos société: {e}")
            return {
                'nom': 'Société',
                'adresse': '',
                'ville': '',
                'contact': ''
            }

    def show_error_message(self):
        """Affiche un message d'erreur si la connexion échoue"""
        error_label = ctk.CTkLabel(
            self, 
            text="Erreur de connexion à la base de données",
            font=("Arial", 16, "bold"),
            text_color="red"
        )
        error_label.pack(expand=True, pady=50)

    def create_widgets(self):
        # Cadre principal
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(expand=True, fill="both", padx=10, pady=10)

        # Cadre de saisie
        self.input_frame = ctk.CTkFrame(main_frame)
        self.input_frame.pack(fill="x", pady=5)
        
        self.input_frame.grid_columnconfigure(0, weight=1)
        self.input_frame.grid_columnconfigure(1, weight=1)
        self.input_frame.grid_columnconfigure(2, weight=1)
        
        ctk.CTkLabel(self.input_frame, text="Date de l'absence:").grid(row=0, column=0, padx=5, pady=5, sticky="e")
        self.date_entry = DateEntry(self.input_frame, width=16, background='darkblue',
                                foreground='white', borderwidth=2, date_pattern='yyyy-mm-dd')
        self.date_entry.grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(self.input_frame, text="Observation:").grid(row=1, column=0, padx=5, pady=5, sticky="e")
        self.observation_entry = ctk.CTkEntry(self.input_frame, width=200)
        self.observation_entry.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(self.input_frame, text="Nombre d'heures:").grid(row=1, column=2, padx=5, pady=5, sticky="e")
        self.nbre_heure_entry = ctk.CTkEntry(self.input_frame)
        self.nbre_heure_entry.grid(row=1, column=3, padx=5, pady=5, sticky="w")

        # Cadre de recherche et boutons
        self.search_frame = ctk.CTkFrame(main_frame)
        self.search_frame.pack(fill="x", pady=5)
        
        self.search_frame.grid_columnconfigure(0, weight=1)
        self.search_frame.grid_columnconfigure(1, weight=1)

        self.search_entry = ctk.CTkEntry(self.search_frame, placeholder_text="Rechercher par matricule, nom ou prénom")
        self.search_entry.grid(row=0, column=0, padx=5, pady=5, sticky="ew")
        self.search_entry.bind("<Return>", self.search_personnel)
        
        self.search_button = ctk.CTkButton(self.search_frame, text="Rechercher", command=self.search_personnel)
        self.search_button.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        
        self.validate_button = ctk.CTkButton(self.search_frame, text="Valider", command=self.valider_absence)
        self.validate_button.grid(row=0, column=2, padx=5, pady=5, sticky="ew")
        
        # Tableaux des personnels
        self.personnel_tree = ttk.Treeview(main_frame, columns=("ID", "Nom", "Prénom", "Matricule", "Fonction"), show="headings")
        self.personnel_tree.heading("ID", text="ID")
        self.personnel_tree.heading("Nom", text="Nom")
        self.personnel_tree.heading("Prénom", text="Prénom")
        self.personnel_tree.heading("Matricule", text="Matricule")
        self.personnel_tree.heading("Fonction", text="Fonction")
        self.personnel_tree.column("ID", width=50)
        self.personnel_tree.column("Nom", width=150)
        self.personnel_tree.column("Prénom", width=150)
        self.personnel_tree.column("Matricule", width=100)
        self.personnel_tree.column("Fonction", width=100)
        
        self.personnel_tree.pack(fill="both", expand=True, padx=5, pady=5)
        self.personnel_tree.bind("<<TreeviewSelect>>", self.on_personnel_select)
        
        # Boutons d'action
        self.action_frame = ctk.CTkFrame(main_frame)
        self.action_frame.pack(fill="x", pady=5)
        
        ctk.CTkButton(self.action_frame, text="Générer PDF", command=self.generer_pdf).pack(side="left", padx=5)
        ctk.CTkButton(self.action_frame, text="Mise à jour des absences", command=self.open_update_window).pack(side="left", padx=5)
        ctk.CTkButton(self.action_frame, text="Imprimer", command=self.imprimer).pack(side="right", padx=5)

        self.personnel_selectionne_id = None

    def search_personnel(self, event=None):
        search_term = self.search_entry.get().strip()
        if not search_term:
            messagebox.showwarning("Recherche", "Veuillez entrer un terme de recherche.")
            return

        for item in self.personnel_tree.get_children():
            self.personnel_tree.delete(item)

        try:
            query = """
                SELECT p.id, p.nom, p.prenom, p.matricule, f.designationfonction
                FROM tb_personnel p
                JOIN tb_fonction f ON p.idfonction = f.idfonction
                WHERE p.matricule ILIKE %s OR p.nom ILIKE %s OR p.prenom ILIKE %s
            """
            self.cursor.execute(query, (f"%{search_term}%", f"%{search_term}%", f"%{search_term}%"))
            personnels = self.cursor.fetchall()
            
            if not personnels:
                messagebox.showinfo("Recherche", "Aucun personnel trouvé.")
                return

            for personnel in personnels:
                self.personnel_tree.insert("", "end", values=personnel)
        except psycopg2.Error as e:
            messagebox.showerror("Erreur BD", f"Erreur lors de la recherche des personnels : {e}")

    def on_personnel_select(self, event):
        selected_item = self.personnel_tree.focus()
        if selected_item:
            values = self.personnel_tree.item(selected_item, 'values')
            self.personnel_selectionne_id = values[0]

    def valider_absence(self):
        if not self.personnel_selectionne_id:
            messagebox.showwarning("Sélection requise", "Veuillez sélectionner un personnel dans la liste.")
            return

        date_absence = self.date_entry.get_date()
        observation = self.observation_entry.get()
        nbre_heure_str = self.nbre_heure_entry.get()

        if not (date_absence and nbre_heure_str):
            messagebox.showwarning("Champs manquants", "Veuillez remplir tous les champs (Date, Nombre d'heures).")
            return
        
        try:
            nbre_heure = int(nbre_heure_str)

            self.cursor.execute("""
                INSERT INTO tb_absence (
                    idpers, date, observation, nbreheureabs
                ) VALUES (%s, %s, %s, %s)
            """, (self.personnel_selectionne_id, date_absence, observation, nbre_heure))
            
            self.conn.commit()
            messagebox.showinfo("Succès", "Absence enregistrée avec succès.")
            self.clear_input_fields()

        except ValueError:
            messagebox.showerror("Erreur", "Le nombre d'heures doit être un nombre entier.")
        except psycopg2.Error as e:
            self.conn.rollback()
            messagebox.showerror("Erreur BD", f"Erreur lors de l'enregistrement de l'absence : {e}")

    def create_pdf_header(self):
        """Crée l'en-tête du PDF avec les informations de la société."""
        styles = getSampleStyleSheet()
        
        # Style pour le nom de la société
        nom_style = ParagraphStyle(
            'NomSociete',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#1a5490'),
            spaceAfter=6,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        )
        
        # Style pour les autres infos
        info_style = ParagraphStyle(
            'InfoSociete',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#333333'),
            spaceAfter=3,
            alignment=TA_CENTER
        )
        
        elements = []
        
        # Nom de la société
        elements.append(Paragraph(self.info_societe['nom'], nom_style))
        
        # Adresse
        if self.info_societe['adresse']:
            elements.append(Paragraph(self.info_societe['adresse'], info_style))
        
        # Ville
        if self.info_societe['ville']:
            elements.append(Paragraph(self.info_societe['ville'], info_style))
        
        # Contact
        if self.info_societe['contact']:
            elements.append(Paragraph(f"Tél: {self.info_societe['contact']}", info_style))
        
        # Ligne de séparation
        elements.append(Spacer(1, 0.2*inch))
        
        return elements

    def generer_pdf(self):
        try:
            self.cursor.execute("""
                SELECT
                    p.matricule, p.nom, p.prenom, f.designationfonction AS fonction,
                    a.date, a.observation, a.nbreheureabs
                FROM tb_absence a
                JOIN tb_personnel p ON a.idpers = p.id
                JOIN tb_fonction f ON p.idfonction = f.idfonction
                ORDER BY a.date DESC, p.nom ASC
            """)
            absences = self.cursor.fetchall()

            if not absences:
                messagebox.showinfo("Génération PDF", "Aucune absence à exporter.")
                return

            # Demander où enregistrer le fichier
            filepath = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                filetypes=[("Fichier PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
                title="Enregistrer le fichier PDF des absences"
            )

            if not filepath:
                return

            doc = SimpleDocTemplate(filepath, pagesize=landscape(letter),
                                  topMargin=0.5*inch, bottomMargin=0.5*inch)
            elements = []

            # Ajouter l'en-tête de la société
            elements.extend(self.create_pdf_header())

            styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=14,
                textColor=colors.HexColor('#1a5490'),
                spaceAfter=12,
                alignment=TA_CENTER,
                fontName='Helvetica-Bold'
            )
            
            title = Paragraph("Liste des Absences de Personnel", title_style)
            elements.append(title)
            elements.append(Spacer(1, 0.2*inch))
            
            # En-têtes du tableau
            data = [["Matricule", "Nom", "Prénom", "Fonction", "Date d'absence", "Observation", "Nb d'heures"]]
            for row in absences:
                # Formater la date si c'est un objet date
                row_list = list(row)
                if isinstance(row_list[4], datetime):
                    row_list[4] = row_list[4].strftime('%d/%m/%Y')
                data.append(row_list)

            table_style = TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a5490')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#1a5490')),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f0f0')])
            ])
            
            table = Table(data)
            table.setStyle(table_style)
            elements.append(table)
            
            doc.build(elements)
            messagebox.showinfo("Succès", "Le PDF a été généré avec succès.")
            
            # Ouvrir automatiquement le PDF
            self.open_pdf(filepath)

        except psycopg2.Error as e:
            messagebox.showerror("Erreur BD", f"Erreur lors de la génération du PDF : {e}")
        except Exception as e:
            messagebox.showerror("Erreur", f"Une erreur inattendue s'est produite lors de la génération du PDF : {e}")

    def imprimer(self):
        try:
            # Créer un fichier temporaire dans le dossier temp du système
            import tempfile
            temp_dir = tempfile.gettempdir()
            filepath = os.path.join(temp_dir, f"absences_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")

            self.generer_pdf_pour_impression(filepath)

            # Ouvrir automatiquement le PDF pour aperçu
            self.open_pdf(filepath)

        except Exception as e:
            messagebox.showerror("Erreur d'impression", f"Erreur lors de l'impression : {e}")

    def open_pdf(self, filepath):
        """Ouvre le fichier PDF avec le lecteur par défaut du système."""
        try:
            if sys.platform == "win32":
                os.startfile(filepath)
            elif sys.platform == "darwin":  # macOS
                subprocess.call(["open", filepath])
            else:  # Linux
                subprocess.call(["xdg-open", filepath])
        except Exception as e:
            print(f"Erreur lors de l'ouverture du PDF : {e}")
            messagebox.showwarning("Aperçu PDF", 
                                 f"Le PDF a été créé mais impossible de l'ouvrir automatiquement.\nFichier: {filepath}")

    def generer_pdf_pour_impression(self, filepath):
        try:
            self.cursor.execute("""
                SELECT
                    p.matricule, p.nom, p.prenom, f.designationfonction AS fonction,
                    a.date, a.observation, a.nbreheureabs
                FROM tb_absence a
                JOIN tb_personnel p ON a.idpers = p.id
                JOIN tb_fonction f ON p.idfonction = f.idfonction
                ORDER BY a.date DESC, p.nom ASC
            """)
            absences = self.cursor.fetchall()

            if not absences:
                raise Exception("Aucune absence à imprimer.")

            doc = SimpleDocTemplate(filepath, pagesize=landscape(letter),
                                  topMargin=0.5*inch, bottomMargin=0.5*inch)
            elements = []

            # Ajouter l'en-tête de la société
            elements.extend(self.create_pdf_header())

            styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=14,
                textColor=colors.HexColor('#1a5490'),
                spaceAfter=12,
                alignment=TA_CENTER,
                fontName='Helvetica-Bold'
            )
            
            title = Paragraph("Liste des Absences des Personnels", title_style)
            elements.append(title)
            elements.append(Spacer(1, 0.2*inch))
            
            data = [["Matricule", "Nom", "Prénom", "Fonction", "Date d'absence", "Observation", "Nb d'heures"]]
            for row in absences:
                # Formater la date si c'est un objet date
                row_list = list(row)
                if isinstance(row_list[4], datetime):
                    row_list[4] = row_list[4].strftime('%d/%m/%Y')
                data.append(row_list)

            table_style = TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a5490')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#1a5490')),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f0f0')])
            ])
            
            table = Table(data)
            table.setStyle(table_style)
            elements.append(table)
            
            doc.build(elements)

        except Exception as e:
            raise e

    def open_update_window(self):
        try:
            # Passez la connexion et le curseur existants
            self._page_absenceMJ_window = PageAbsenceMJ(self.master, self.conn, self.cursor)
            self._page_absenceMJ_window.grab_set()
            self._page_absenceMJ_window.focus_set()

        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'ouvrir la fenêtre de mise à jour : {e}")

    def clear_input_fields(self):
        self.date_entry.set_date(datetime.now().date())
        self.observation_entry.delete(0, ctk.END)
        self.nbre_heure_entry.delete(0, ctk.END)
        self.personnel_tree.delete(*self.personnel_tree.get_children())
        self.personnel_selectionne_id = None
        self.search_entry.delete(0, ctk.END)

    @staticmethod
    def launch(master, session_data=None):
        """Méthode statique pour lancer la page (compatibilité avec app_main)"""
        page = PageAbsence(master)
        return page


if __name__ == "__main__":
    root = ctk.CTk()
    root.title("Page Absences Personnel")
    root.geometry("800x600")
    page_instance = PageAbsence(root)
    page_instance.pack(expand=True, fill="both")
    root.mainloop()