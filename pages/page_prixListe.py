import customtkinter as ctk
from tkinter import ttk, messagebox
import psycopg2
import json

# page_prixSaisie doit rester optionnel
try:
    from page_prixSaisie import PagePrixSaisie
except ImportError:
    PagePrixSaisie = None


class PagePrixListe(ctk.CTkFrame):
    def __init__(self, parent, db_connector=None, initial_idarticle=None, iduser=1):
        """
        parent          : conteneur parent (frame)
        db_connector    : optionnel (non utilisé directement ici, gardé pour compatibilité)
        initial_idarticle: code article (string ou int). Si fourni, la liste est filtrée sur ce code.
        iduser          : identifiant utilisateur (utilisé pour PagePrixSaisie)
        """
        super().__init__(parent)

        # Stocker les paramètres
        self.db_connector = db_connector
        # On préfère travailler avec le 'code article' : on accepte initial_idarticle comme tel
        self.code_article = str(initial_idarticle).zfill(10) if initial_idarticle else None
        self.iduser = iduser

        self.configure(fg_color="white")

        # Mapping item_id -> code_article (brut tel que dans DB)
        self.code_mapping = {}

        # Grille
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Widgets
        self.create_search_frame()
        self.create_treeview()

        # Label compteur
        self.lbl_count = ctk.CTkLabel(self, text="Nombre d'articles: 0", font=("Arial", 12))
        self.lbl_count.grid(row=2, column=0, pady=10, sticky="w", padx=20)

        # Chargement initial (si code_article est fourni, la méthode load_data le prendra en compte)
        self.load_data()

    def create_search_frame(self):
        """Créer le cadre de recherche"""
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.grid(row=0, column=0, pady=20, padx=20, sticky="ew")
        search_frame.grid_columnconfigure(1, weight=1)

        lbl_search = ctk.CTkLabel(search_frame, text="Rechercher:", font=("Arial", 14, "bold"))
        lbl_search.grid(row=0, column=0, padx=(0, 10))

        self.entry_search = ctk.CTkEntry(
            search_frame,
            placeholder_text="Code Article, Nom, Unité ou Prix...",
            height=35,
            font=("Arial", 12)
        )
        self.entry_search.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        self.entry_search.bind("<KeyRelease>", self.search_data)

        btn_search = ctk.CTkButton(
            search_frame,
            text="🔍 Rechercher",
            command=self.search_data,
            height=35,
            font=("Arial", 12)
        )
        btn_search.grid(row=0, column=2)

    def create_treeview(self):
        """Créer le treeview avec les colonnes"""
        tree_frame = ctk.CTkFrame(self, fg_color="white")
        tree_frame.grid(row=1, column=0, pady=10, padx=20, sticky="nsew")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical")
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal")

        self.tree = ttk.Treeview(
            tree_frame,
            columns=("code", "nom", "unite", "prix"),
            show="headings",
            yscrollcommand=vsb.set,
            xscrollcommand=hsb.set,
            height=15
        )

        vsb.config(command=self.tree.yview)
        hsb.config(command=self.tree.xview)

        self.tree.heading("code", text="Code Article")
        self.tree.heading("nom", text="Nom d'article")
        self.tree.heading("unite", text="Unité")
        self.tree.heading("prix", text="Prix")

        self.tree.column("code", width=150, anchor="center")
        self.tree.column("nom", width=300, anchor="w")
        self.tree.column("unite", width=150, anchor="center")
        self.tree.column("prix", width=150, anchor="e")

        # mapping initialisé
        self.code_mapping = {}

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Treeview",
            background="white",
            foreground="black",
            rowheight=30,
            fieldbackground="white",
            font=("Arial", 11)
        )
        style.configure(
            "Treeview.Heading",
            background="#1f538d",
            foreground="white",
            font=("Arial", 12, "bold")
        )
        style.map("Treeview", background=[("selected", "#1f538d")])

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        # Double-clic
        self.tree.bind("<Double-Button-1>", self.on_double_click)

    def connect_db(self):
        """Connexion à la base de données PostgreSQL via config.json"""
        try:
            with open('config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
                db_config = config.get('database', {})
            conn = psycopg2.connect(
                host=db_config.get('host'),
                user=db_config.get('user'),
                password=db_config.get('password'),
                database=db_config.get('database'),
                port=db_config.get('port')
            )
            return conn
        except FileNotFoundError:
            messagebox.showerror("Erreur de configuration", "Fichier 'config.json' non trouvé.")
            return None
        except KeyError:
            messagebox.showerror("Erreur de configuration", "Clés de base de données manquantes dans 'config.json'.")
            return None
        except psycopg2.Error as err:
            messagebox.showerror("Erreur de connexion", f"Erreur de connexion à PostgreSQL : {err}")
            return None
        except UnicodeDecodeError as err:
            messagebox.showerror("Erreur d'encodage", f"Problème d'encodage du fichier de configuration : {err}")
            return None

    def load_data(self, search_term=""):
        """
        Charger les données :
        - si search_term non vide => recherche flexible
        - elif self.code_article fourni => filtrage exact sur code article (LPAD 10)
        - sinon => lister tout
        """
        # vider treeview
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.code_mapping = {}

        conn = self.connect_db()
        if not conn:
            return

        try:
            cursor = conn.cursor()

            query = """
            SELECT 
                u.codearticle::TEXT,
                a.designation,
                u.designationunite,
                COALESCE(
                    (SELECT p.prix 
                     FROM tb_prix p 
                     WHERE p.idunite = u.idunite 
                     AND p.deleted = 0
                     ORDER BY p.dateregistre DESC 
                     LIMIT 1), 
                    0
                ) as prix
            FROM tb_unite u
            INNER JOIN tb_article a ON u.idarticle = a.idarticle
            WHERE u.deleted = 0 AND a.deleted = 0
            """

            params = []

            if search_term:
                # recherche insensible à la casse pour designation/unite, codearticle et prix (text)
                query += """
                AND (
                    LPAD(u.codearticle::TEXT, 10, '0') LIKE %s OR
                    LOWER(a.designation) LIKE LOWER(%s) OR
                    LOWER(u.designationunite) LIKE LOWER(%s) OR
                    COALESCE((SELECT p.prix 
                          FROM tb_prix p 
                          WHERE p.idunite = u.idunite
                          AND p.deleted = 0
                          ORDER BY p.dateregistre DESC 
                          LIMIT 1), 0)::TEXT LIKE %s
                )
                """
                pattern = f"%{search_term}%"
                params = [pattern, pattern, pattern, pattern]
                cursor.execute(query + " ORDER BY u.codearticle", params)

            elif self.code_article:
                # Filtrer exactement par code article (format 10 chiffres)
                query += " AND LPAD(u.codearticle::TEXT, 10, '0') = %s"
                params = [self.code_article.zfill(10)]
                cursor.execute(query + " ORDER BY u.codearticle", params)
            else:
                cursor.execute(query + " ORDER BY u.codearticle")

            rows = cursor.fetchall()

            for row in rows:
                code_db = row[0] if row[0] is not None else ""
                nom = row[1] if row[1] is not None else ""
                unite = row[2] if row[2] is not None else ""
                prix = row[3] if row[3] is not None else 0

                # Format prix en français (1 234,56)
                try:
                    prix_format = f"{float(prix):,.2f}".replace('.', '#').replace(',', '.').replace('#', ',')
                except (ValueError, TypeError):
                    prix_format = "0,00"

                item_id = self.tree.insert("", "end", values=(code_db, nom, unite, prix_format))
                self.code_mapping[item_id] = code_db

            count = len(rows)
            self.lbl_count.configure(text=f"Nombre d'articles: {count}")

            cursor.close()
            conn.close()

        except psycopg2.Error as err:
            messagebox.showerror("Erreur", f"Erreur lors du chargement des données : {err}")
            if conn:
                conn.close()
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur inattendue lors du chargement : {e}")
            if conn:
                conn.close()

    def search_data(self, event=None):
        search_term = self.entry_search.get().strip()
        # S'il y a un code_article fixé et que la recherche est vide, on conserve le filtre code_article.
        # si la recherche est non vide, on fait une recherche globale (remplace le filtre code_article)
        if search_term:
            self.load_data(search_term)
        else:
            # Si aucun terme et self.code_article présent, reload filtré
            self.load_data("")

    def on_double_click(self, event):
        selection = self.tree.selection()
        if not selection:
            return

        item_id = selection[0]
        code_article = self.code_mapping.get(item_id)

        if not code_article:
            messagebox.showerror("Erreur", "Impossible de récupérer le code article")
            return

        self.open_saisie_window(code_article)

    def open_saisie_window(self, code_article):
        """Ouvrir la fenêtre de saisie des prix. PagePrixSaisie attend (parent, iduser, code_article)"""
        if PagePrixSaisie is None:
            messagebox.showerror("Erreur", "Impossible d'importer page_prixSaisie.py. Veuillez vérifier l'existence du fichier.")
            return

        try:
            saisie_window = ctk.CTkToplevel(self)
            saisie_window.title(f"Saisie Prix - {code_article}")
            saisie_window.geometry("900x700")

            # PagePrixSaisie : on transmet iduser puis code_article (conservé comme avant)
            page_saisie = PagePrixSaisie(saisie_window, self.iduser, code_article)
            page_saisie.pack(fill="both", expand=True)

            # Rafraîchir après fermeture
            saisie_window.protocol("WM_DELETE_WINDOW", lambda: self.on_saisie_close(saisie_window))

        except Exception as err:
            messagebox.showerror("Erreur", f"Erreur lors de l'ouverture de la fenêtre : {err}")

    def on_saisie_close(self, window):
        try:
            window.destroy()
        except Exception:
            pass
        # Recharger: si un code_article est fixé, la reload prendra compte du filtre
        self.load_data()


# Test manuel
if __name__ == "__main__":
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")

    root = ctk.CTk()
    root.title("Liste des Prix")
    root.geometry("1000x700")

    # Exemple 1 : sans filtre
    # page = PagePrixListe(root, db_connector=None, initial_idarticle=None, iduser=1)

    # Exemple 2 : filtrer sur code article (format 10 chiffres ou pas)
    # page = PagePrixListe(root, db_connector=None, initial_idarticle="1009", iduser=1)

    # Pour tester la page sans filtrage :
    page = PagePrixListe(root, db_connector=None, initial_idarticle=None, iduser=1)
    page.pack(fill="both", expand=True)

    root.mainloop()
