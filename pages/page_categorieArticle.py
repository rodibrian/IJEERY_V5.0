import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox, filedialog, ttk # tk.ttk.Treeview requires importing ttk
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

class DatabaseManager:
    def __init__(self):
        self.db_params = self._load_db_config()
        self.conn = None
        self.cursor = None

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
        """Returns the database connection if connected, otherwise attempts to connect."""
        if self.conn is None or getattr(self.conn, 'closed', True):
            if self.connect():
                return self.conn
            else:
                return None
        return self.conn

class PageCategorieArticle(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent)
        
        # Connexion à la base de données
        db_manager = DatabaseManager()
        self.conn = db_manager.get_connection()

        if self.conn is None:
            messagebox.showerror("Erreur de connexion", "Impossible de se connecter à la base de données.")
            return

        try:
            self.cursor = self.conn.cursor()
            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS tb_categoriearticle (
                    idca SERIAL PRIMARY KEY,
                    designationcat VARCHAR(75)
                )
                """
            )
            self.conn.commit()
        except psycopg2.Error as err:
            messagebox.showerror("Erreur de base de données", f"Erreur lors de la vérification de la table : {err}")
            self.conn = None
            self.cursor = None

       # Interface Elements
        ctk.CTkLabel(self, text="Désignation Catégorie:").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.entry_designationcat = ctk.CTkEntry(self)
        self.entry_designationcat.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        self.entry_designationcat.configure(justify="left")

        # Buttons
        self.save_button = ctk.CTkButton(self, text="Enregistrer", fg_color="#2ecc71", 
        hover_color="#27ae60",command=self.enregistrer)
        self.save_button.grid(row=2, column=0, padx=10, pady=10, sticky="ew")

        self.modify_button = ctk.CTkButton(self, text="Modifier", fg_color="#3498db",
        hover_color="#2980b9",command=self.modifier)
        self.modify_button.grid(row=2, column=1, padx=10, pady=10, sticky="ew")

        self.delete_button = ctk.CTkButton(self, text="Supprimer", fg_color="#e74c3c",
        hover_color="#c0392b",command=self.supprimer)
        self.delete_button.grid(row=3, column=0, padx=10, pady=5, sticky="ew")

        self.clear_button = ctk.CTkButton(self, text="Vider", command=self.vider)
        self.clear_button.grid(row=3, column=1, padx=10, pady=5, sticky="ew")

        # Treeview Configuration
        # CORRECTION : Le Treeview doit inclure toutes les colonnes de la requête SELECT
        # y compris l'ID (idca) pour les opérations de modification/suppression.
        columns_with_id = ("idca", "designationcat") 
        
        self.tree = ctk.CTkScrollableFrame(self)
        self.tree.grid(row=5, column=0, columnspan=4, padx=10, pady=10, sticky="nsew")

        # Style pour le Treeview (nécessaire car CustomTkinter n'a pas de Treeview intégré)
        style = ttk.Style()
        style.theme_use("default") # Utiliser le thème par défaut de Tkinter
        style.configure("Treeview", 
                        background="#D3D3D3", 
                        foreground="black", 
                        rowheight=25, 
                        fieldbackground="#D3D3D3")
        style.map('Treeview', 
                  background=[('selected', '#347083')])

        self.treeview = ttk.Treeview(self.tree, columns=columns_with_id, show='headings')
        self.treeview.pack(expand=True, fill="both")

        # Configuration des colonnes et masquage de l'ID
        for col in columns_with_id:
            if col == "idca":
                self.treeview.heading(col, text="ID")
                self.treeview.column(col, width=0, stretch=tk.NO) # Masquer la colonne ID
            else:
                self.treeview.heading(col, text=col.capitalize(), anchor="w")
                self.treeview.column(col, width=200, anchor="w")

        self.treeview.bind("<<TreeviewSelect>>", self.remplir_champs)

        # Assurer que le Treeview utilise tout l'espace vertical disponible
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(1, weight=1) # Permettre à l'entrée de s'étendre un peu

        # Initial load
        self.charger_categoriearticle()

    def charger_categoriearticle(self):
        if not self.conn or self.cursor is None:
            return
        for i in self.treeview.get_children():
            self.treeview.delete(i)
        try:
            # Récupérer l'ID et la désignation
            self.cursor.execute("SELECT idca, designationcat FROM tb_categoriearticle ORDER BY idca")
            for row in self.cursor.fetchall():
                self.treeview.insert('', 'end', values=row)
        except Exception as e:
            messagebox.showerror("Erreur de chargement", f"Impossible de charger les données : {e}")

    def enregistrer(self):
        if not self.conn:
            messagebox.showerror("Erreur", "Connexion à la base de données non établie.")
            return
        
        designationcat = self.entry_designationcat.get().strip() # Nettoyer les espaces
        
        if not designationcat:
            messagebox.showwarning("Attention", "La désignation ne peut pas être vide.")
            return

        try:
            # 1. VÉRIFIER L'UNICITÉ
            self.cursor.execute("SELECT 1 FROM tb_categoriearticle WHERE designationcat = %s", (designationcat,))
            if self.cursor.fetchone():
                messagebox.showwarning("Attention", f"La Catégorie Article '{designationcat}' existe déjà. Veuillez choisir une autre désignation.")
                return

            # 2. Insertion si la vérification est passée
            self.cursor.execute("INSERT INTO tb_categoriearticle (designationcat) VALUES (%s)", (designationcat,))
            self.conn.commit()
            self.charger_categoriearticle()
            self.vider()
            messagebox.showinfo("Succès", "Catégorie Article enregistrée avec succès.")
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de l'enregistrement : {e}")

    def modifier(self):
        if not self.conn:
            messagebox.showerror("Erreur", "Connexion à la base de données non établie.")
            return
        selected = self.treeview.selection()
        if not selected:
            messagebox.showwarning("Attention", "Sélectionnez une ligne à modifier.")
            return
            
        designationcat = self.entry_designationcat.get().strip()
        if not designationcat:
            messagebox.showwarning("Attention", "La nouvelle désignation ne peut pas être vide.")
            return
            
        try:
            # L'ID est à l'index 0
            idca = self.treeview.item(selected[0])['values'][0] 
            
            self.cursor.execute("UPDATE tb_categoriearticle SET designationcat=%s WHERE idca=%s",
                               (designationcat, idca))
            self.conn.commit()
            self.charger_categoriearticle() # Méthode corrigée
            self.vider()
            messagebox.showinfo("Succès", "Catégorie Article modifiée.")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de la modification : {e}")


    def supprimer(self):
        if not self.conn:
            messagebox.showerror("Erreur", "Connexion à la base de données non établie.")
            return
        selected = self.treeview.selection()
        if not selected:
            messagebox.showwarning("Attention", "Sélectionnez une ligne à supprimer.")
            return
        
        if not messagebox.askyesno("Confirmation", "Êtes-vous sûr de vouloir supprimer cette catégorie ?"):
            return

        try:
            # L'ID est à l'index 0
            idca = self.treeview.item(selected[0])['values'][0]
            
            self.cursor.execute("DELETE FROM tb_categoriearticle WHERE idca=%s", (idca,))
            self.conn.commit()
            self.charger_categoriearticle() # Méthode corrigée
            self.vider()
            messagebox.showinfo("Succès", "Catégorie Article supprimée.")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de la suppression : {e}")

    def remplir_champs(self, event):
        selected = self.treeview.selection()
        if selected:
            values = self.treeview.item(selected[0])['values']
            self.entry_designationcat.delete(0, tk.END)
            # La désignation est à l'index 1 (après l'ID à l'index 0)
            self.entry_designationcat.insert(0, values[1]) 

    def vider(self):
        self.entry_designationcat.delete(0, tk.END)
        # Désélectionner les éléments du Treeview
        self.treeview.selection_remove(self.treeview.selection())


if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")

    app = ctk.CTk()
    app.title("Gestion Catégorie Article (CustomTkinter)")
    app.geometry("400x400")

    fonction_page = PageCategorieArticle(app)
    fonction_page.pack(fill="both", expand=True, padx=10, pady=10)

    app.mainloop()