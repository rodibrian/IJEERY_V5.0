import tkinter as tk
from tkinter import messagebox, scrolledtext
import psycopg2
import os
from config_loader import get_db_connection_params

# Charger la configuration depuis config.json
_db_params = get_db_connection_params()
SERVER_USER = _db_params['user']
SERVER_PASSWORD = _db_params['password']
SERVER_HOST = _db_params['host']
SERVER_PORT = _db_params['port']

SQL_FILE_PATH = r"C:\Program Files\PostgreSQL\16\doc\listetable.txt"

# Créer une base de données
def creer_base():
    nom_bdd = entry_bdd.get().strip()
    if not nom_bdd:
        messagebox.showwarning("Attention", "Veuillez entrer un nom de base de données.")
        return

    try:
        conn = psycopg2.connect(
            dbname="postgres",
            user=SERVER_USER,
            password=SERVER_PASSWORD,
            host=SERVER_HOST,
            port=SERVER_PORT
        )
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute(f"CREATE DATABASE {nom_bdd}")
        log_console.insert(tk.END, f"✅ Base '{nom_bdd}' créée avec succès.\n")
        cur.close()
        conn.close()
    except psycopg2.errors.DuplicateDatabase:
        messagebox.showerror("Erreur", f"La base '{nom_bdd}' existe déjà.")
    except Exception as e:
        messagebox.showerror("Erreur", f"Erreur lors de la création de la base :\n{e}")

# Créer les tables depuis un fichier .txt
def creer_tables():
    nom_bdd = entry_bdd.get().strip()
    if not nom_bdd:
        messagebox.showwarning("Attention", "Veuillez entrer le nom de la base.")
        return

    if not os.path.exists(SQL_FILE_PATH):
        messagebox.showerror("Erreur", f"Fichier introuvable :\n{SQL_FILE_PATH}")
        return

    try:
        with open(SQL_FILE_PATH, 'r', encoding='utf-8') as fichier:
            contenu_sql = fichier.read()
            requetes = [req.strip() for req in contenu_sql.split(';') if req.strip()]

        conn = psycopg2.connect(
            dbname=nom_bdd,
            user=SERVER_USER,
            password=SERVER_PASSWORD,
            host=SERVER_HOST,
            port=SERVER_PORT
        )
        cur = conn.cursor()

        total = len(requetes)
        for i, requete in enumerate(requetes, 1):
            try:
                cur.execute(requete + ';')
                log_console.insert(tk.END, f"[{i}/{total}] ✅ Table créée avec succès.\n")
            except Exception as e:
                log_console.insert(tk.END, f"[{i}/{total}] ❌ Erreur : {e}\n")
            log_console.see(tk.END)
            fen.update_idletasks()

        conn.commit()
        cur.close()
        conn.close()

        log_console.insert(tk.END, "\n✅ Toutes les tables ont été traitées.\n")
        messagebox.showinfo("Succès", "Création des tables terminée.")
    except Exception as e:
        messagebox.showerror("Erreur", f"Erreur lors de la création des tables :\n{e}")

# Fenêtre principale
fen = tk.Tk()
fen.title("Création Base de Données")
fen.geometry("500x400")
fen.resizable(False, False)
fen.iconbitmap("dds.ico")

# Widgets
tk.Label(fen, text="Nom de la base de données :").pack(pady=5)

entry_bdd = tk.Entry(fen, width=40)
entry_bdd.pack(pady=5)

btn_creer_bdd = tk.Button(fen, text="Créer la base de données", bg="#207561", fg="white", command=creer_base)
btn_creer_bdd.pack(pady=5)

btn_creer_tables = tk.Button(fen, text="Créer les tables", bg="#205080", fg="white", command=creer_tables)
btn_creer_tables.pack(pady=5)

tk.Label(fen, text="Journal de création des tables :").pack(pady=5)

log_console = scrolledtext.ScrolledText(fen, height=12, width=60, font=("Courier", 9))
log_console.pack(pady=5)

fen.mainloop()
