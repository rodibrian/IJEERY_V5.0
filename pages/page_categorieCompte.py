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

class PageCategorieCompte(ctk.CTkToplevel):
    def __init__(self, master=None):
        super().__init__(master)
        
        self.title("Gestion des Catégories")
        self.geometry("400x400")
        if master:
            self.transient(master)
            self.grab_set()
        
        # Connexion à la base de données
        db_manager = DatabaseManager()
        self.conn = db_manager.get_connection()

        if self.conn is None:
            messagebox.showerror("Erreur de connexion", "Impossible de se connecter à la base de données.")
            return

        try:
            self.cursor = self.conn.cursor()
            # CORRECTION : Utilisation de idcc pour être cohérent avec le reste du code
            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS tb_categoriecompte (
                    idcc SERIAL PRIMARY KEY,
                    categoriecompte VARCHAR(75)
                )
                """
            )
            self.conn.commit()
        except psycopg2.Error as err:
            messagebox.showerror("Erreur de base de données", f"Erreur lors de la vérification de la table : {err}")

       # Interface Elements
        ctk.CTkLabel(self, text="Désignation Catégorie:").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        
        # CORRECTION : On garde un nom cohérent ici
        self.entry_catCompte = ctk.CTkEntry(self)
        self.entry_catCompte.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        self.entry_catCompte.configure(justify="left")

        # Buttons
        self.save_button = ctk.CTkButton(self, text="Enregistrer", fg_color="#2ecc71", 
        hover_color="#27ae60", command=self.enregistrer)
        self.save_button.grid(row=2, column=0, padx=10, pady=10, sticky="ew")

        self.modify_button = ctk.CTkButton(self, text="Modifier", fg_color="#3498db",
        hover_color="#2980b9", command=self.modifier)
        self.modify_button.grid(row=2, column=1, padx=10, pady=10, sticky="ew")

        self.delete_button = ctk.CTkButton(self, text="Supprimer", fg_color="#e74c3c",
        hover_color="#c0392b", command=self.supprimer)
        self.delete_button.grid(row=3, column=0, padx=10, pady=5, sticky="ew")

        self.clear_button = ctk.CTkButton(self, text="Vider", command=self.vider)
        self.clear_button.grid(row=3, column=1, padx=10, pady=5, sticky="ew")

        # Treeview Configuration
        columns_with_id = ("idcc", "categoriecompte") 
        
        self.tree = ctk.CTkScrollableFrame(self)
        self.tree.grid(row=5, column=0, columnspan=4, padx=10, pady=10, sticky="nsew")

        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", background="#D3D3D3", foreground="black", rowheight=25, fieldbackground="#D3D3D3")
        style.map('Treeview', background=[('selected', '#347083')])

        self.treeview = ttk.Treeview(self.tree, columns=columns_with_id, show='headings')
        self.treeview.pack(expand=True, fill="both")

        for col in columns_with_id:
            if col == "idcc":
                self.treeview.heading(col, text="ID")
                self.treeview.column(col, width=0, stretch=tk.NO)
            else:
                self.treeview.heading(col, text="Désignation", anchor="w")
                self.treeview.column(col, width=200, anchor="w")

        self.treeview.bind("<<TreeviewSelect>>", self.remplir_champs)

        self.grid_rowconfigure(5, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self.charger_categoriecompte()

    def charger_categoriecompte(self):
        if not self.conn or self.cursor is None:
            return
        for i in self.treeview.get_children():
            self.treeview.delete(i)
        try:
            self.cursor.execute("SELECT idcc, categoriecompte FROM tb_categoriecompte ORDER BY idcc")
            for row in self.cursor.fetchall():
                self.treeview.insert('', 'end', values=row)
        except Exception as e:
            messagebox.showerror("Erreur de chargement", f"Impossible de charger les données : {e}")

    def enregistrer(self):
        if not self.conn:
            messagebox.showerror("Erreur", "Connexion à la base de données non établie.")
            return
        
        catCompte = self.entry_catCompte.get().strip()
        
        if not catCompte:
            messagebox.showwarning("Attention", "La désignation ne peut pas être vide.")
            return

        try:
            self.cursor.execute("SELECT 1 FROM tb_categoriecompte WHERE categoriecompte = %s", (catCompte,))
            if self.cursor.fetchone():
                messagebox.showwarning("Attention", f"La Catégorie '{catCompte}' existe déjà.")
                return

            self.cursor.execute("INSERT INTO tb_categoriecompte (categoriecompte) VALUES (%s)", (catCompte,))
            self.conn.commit()
            self.charger_categoriecompte()
            self.vider()
            messagebox.showinfo("Succès", "Catégorie enregistrée.")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de l'enregistrement : {e}")

    def modifier(self):
        selected = self.treeview.selection()
        if not selected:
            messagebox.showwarning("Attention", "Sélectionnez une ligne.")
            return
            
        catCompte = self.entry_catCompte.get().strip()
        if not catCompte:
            messagebox.showwarning("Attention", "Le champ est vide.")
            return
            
        try:
            idcc = self.treeview.item(selected[0])['values'][0] 
            # CORRECTION : Noms de colonnes SQL corrigés (categoriecompte et idcc)
            self.cursor.execute("UPDATE tb_categoriecompte SET categoriecompte=%s WHERE idcc=%s",
                               (catCompte, idcc))
            self.conn.commit()
            self.charger_categoriecompte()
            self.vider()
            messagebox.showinfo("Succès", "Catégorie modifiée.")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de la modification : {e}")

    def supprimer(self):
        selected = self.treeview.selection()
        if not selected:
            messagebox.showwarning("Attention", "Sélectionnez une ligne.")
            return
        
        if not messagebox.askyesno("Confirmation", "Supprimer cette catégorie ?"):
            return

        try:
            idcc = self.treeview.item(selected[0])['values'][0]
            self.cursor.execute("DELETE FROM tb_categoriecompte WHERE idcc=%s", (idcc,))
            self.conn.commit()
            self.charger_categoriecompte()
            self.vider()
            messagebox.showinfo("Succès", "Catégorie supprimée.")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de la suppression : {e}")

    def remplir_champs(self, event):
        selected = self.treeview.selection()
        if selected:
            values = self.treeview.item(selected[0])['values']
            # CORRECTION : Utilisation du bon nom de variable self.entry_catCompte
            self.entry_catCompte.delete(0, tk.END)
            self.entry_catCompte.insert(0, values[1]) 

    def vider(self):
        # CORRECTION : Utilisation du bon nom de variable self.entry_catCompte
        self.entry_catCompte.delete(0, tk.END)
        self.treeview.selection_remove(self.treeview.selection())


if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")

    app = ctk.CTk()
    app.title("Gestion Catégorie Article (CustomTkinter)")
    app.geometry("400x400")

    fonction_page = PageCategorieCompte(app)
    fonction_page.pack(fill="both", expand=True, padx=10, pady=10)

    app.mainloop()