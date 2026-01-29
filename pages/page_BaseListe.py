import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox, filedialog
from tkinter import ttk
import psycopg2
import json
import os
import sys

# Configuration du chemin pour les imports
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
        """Charge la configuration depuis 'config.json'."""
        try:
            config_path = os.path.join(parent_dir, 'config.json')
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config['database']
        except Exception as e:
            print(f"Erreur de configuration : {e}")
            return None

    def connect(self):
        """Établit une connexion à la base de données."""
        if self.db_params is None:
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
            return True
        except Exception as e:
            print(f"Erreur de connexion : {e}")
            return False

    def get_connection(self):
        if self.conn is None or self.conn.closed:
            if self.connect():
                return self.conn
            else:
                return None
        return self.conn

class PageBaseListe(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent)
        
        # Configuration de la grille
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=3)
        self.grid_columnconfigure(2, weight=1)
        self.grid_columnconfigure(3, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # Connexion BDD
        db_manager = DatabaseManager()
        self.conn = db_manager.get_connection()

        if self.conn is None:
            messagebox.showerror("Erreur", "Impossible de se connecter à la base de données.")
            return

        self.cursor = self.conn.cursor()
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS tb_baseliste (
                id SERIAL PRIMARY KEY,
                nombase VARCHAR(75),
                designationbase VARCHAR (75),
                deleted INT DEFAULT 0
            )
        """)
        self.conn.commit()

        # --- Éléments d'interface ---
        ctk.CTkLabel(self, text="Nom de la Base :").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.entry_nombase = ctk.CTkEntry(self)
        self.entry_nombase.grid(row=0, column=1, padx=10, pady=10, sticky="ew")

        ctk.CTkLabel(self, text="Désignation/Adresse :").grid(row=1, column=0, padx=10, pady=10, sticky="w")
        self.entry_designationbase = ctk.CTkEntry(self)
        self.entry_designationbase.grid(row=1, column=1, padx=10, pady=10, sticky="ew")

        # Boutons
        self.save_button = ctk.CTkButton(self, text="Enregistrer", fg_color="#2ecc71", hover_color="#27ae60", command=self.enregistrer)
        self.save_button.grid(row=2, column=0, padx=10, pady=10, sticky="ew")

        self.modify_button = ctk.CTkButton(self, text="Modifier", fg_color="#3498db", hover_color="#2980b9", command=self.modifier)
        self.modify_button.grid(row=2, column=1, padx=10, pady=10, sticky="ew")

        self.delete_button = ctk.CTkButton(self, text="Supprimer", fg_color="#e74c3c", hover_color="#c0392b", command=self.supprimer)
        self.delete_button.grid(row=2, column=2, padx=10, pady=10, sticky="ew")

        self.clear_button = ctk.CTkButton(self, text="Vider", command=self.vider)
        self.clear_button.grid(row=2, column=3, padx=10, pady=10, sticky="ew")

        # --- Treeview ---
        # Note : On affiche ID, Nom et Désignation (Colonnes 0, 1, 2 de la table)
        columns = ("id", "nombase", "designation")
        self.tree_container = ctk.CTkFrame(self)
        self.tree_container.grid(row=3, column=0, columnspan=4, padx=10, pady=10, sticky="nsew")

        self.treeview = ttk.Treeview(self.tree_container, columns=columns, show='headings')
        self.treeview.pack(expand=True, fill="both")

        self.treeview.heading("id", text="ID")
        self.treeview.heading("nombase", text="Base de donnée")
        self.treeview.heading("designation", text="Désignation / Adresse")

        self.treeview.column("id", width=50, anchor="center")
        self.treeview.column("nombase", width=200, anchor="w")
        self.treeview.column("designation", width=300, anchor="w")

        self.treeview.bind("<<TreeviewSelect>>", self.remplir_champs)

        self.charger_base()

    def charger_base(self):
        if not self.conn: return
        for i in self.treeview.get_children():
            self.treeview.delete(i)
        
        # On ne sélectionne que les colonnes nécessaires pour l'affichage
        self.cursor.execute("SELECT id, nombase, designationbase FROM tb_baseliste WHERE deleted = 0 ORDER BY id DESC")
        for row in self.cursor.fetchall():
            self.treeview.insert('', 'end', values=row)

    def enregistrer(self):
        if not self.conn: return
        try:
            nombase = self.entry_nombase.get()
            designation = self.entry_designationbase.get()
            if not nombase:
                messagebox.showwarning("Attention", "Le nom de la base est requis.")
                return

            self.cursor.execute("INSERT INTO tb_baseliste (nombase, designationbase) VALUES (%s, %s)", (nombase, designation))
            self.conn.commit()
            self.charger_base()
            self.vider()
            messagebox.showinfo("Succès", "Base enregistrée.")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de l'enregistrement : {e}")

    def modifier(self):
        selected = self.treeview.selection()
        if not selected:
            messagebox.showwarning("Attention", "Sélectionnez une ligne.")
            return
        try:
            id_ = self.treeview.item(selected[0])['values'][0]
            nombase = self.entry_nombase.get()
            designation = self.entry_designationbase.get()
            
            # Correction SQL : Pas de virgule avant WHERE
            self.cursor.execute("UPDATE tb_baseliste SET nombase=%s, designationbase=%s WHERE id=%s",
                               (nombase, designation, id_))
            self.conn.commit()
            self.charger_base()
            self.vider()
            messagebox.showinfo("Succès", "Base modifiée.")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur modification : {e}")

    def supprimer(self):
        selected = self.treeview.selection()
        if not selected:
            messagebox.showwarning("Attention", "Sélectionnez une ligne.")
            return
        if messagebox.askyesno("Confirmation", "Voulez-vous vraiment supprimer cet élément ?"):
            try:
                id_ = self.treeview.item(selected[0])['values'][0]
                self.cursor.execute("DELETE FROM tb_baseliste WHERE id=%s", (id_,))
                self.conn.commit()
                self.charger_base()
                self.vider()
            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur suppression : {e}")

    def remplir_champs(self, event):
        selected = self.treeview.selection()
        if selected:
            values = self.treeview.item(selected[0])['values']
            self.vider()
            self.entry_nombase.insert(0, values[1])
            self.entry_designationbase.insert(0, values[2])

    def vider(self):
        self.entry_nombase.delete(0, tk.END)
        self.entry_designationbase.delete(0, tk.END)

if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    app = ctk.CTk()
    app.title("Gestion des Bases")
    app.geometry("700x500")
    page = PageBaseListe(app)
    page.pack(fill="both", expand=True, padx=10, pady=10)
    app.mainloop()