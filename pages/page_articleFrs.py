import customtkinter as ctk
import psycopg2
import json
from tkinter import messagebox
from contextlib import contextmanager
from tkinter import ttk, messagebox

# Configuration de base pour customtkinter
ctk.set_appearance_mode("System")  
ctk.set_default_color_theme("blue")

# --- 1. GESTIONNAIRE DE BASE DE DONNÉES (INCHANGÉ) ---

class DatabaseManager:
    """Gère la connexion à PostgreSQL et exécute les requêtes pour l'application."""

    def connect_db(self):
        """Connexion à la base de données PostgreSQL"""
        try:
            with open('config.json') as f:
                config = json.load(f)
                db_config = config['database']

            conn = psycopg2.connect(
                host=db_config['host'],
                user=db_config['user'],
                password=db_config['password'],
                database=db_config['database'],
                port=db_config['port']  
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
        except Exception as e:
            messagebox.showerror("Erreur Inattendue", f"Une erreur inattendue s'est produite: {e}")
            return None

    @contextmanager
    def get_cursor(self):
        """Fournit un curseur et gère la connexion/déconnexion/commit."""
        conn = self.connect_db()
        if conn is None:
            yield None
            return

        try:
            cursor = conn.cursor()
            yield cursor
            conn.commit()
        except psycopg2.Error as err:
            messagebox.showerror("Erreur SQL", f"Une erreur s'est produite lors de l'exécution de la requête : {err}")
            conn.rollback()
            yield None
        finally:
            if conn is not None:
                conn.close()

    def get_article_info(self, code_article):
        """Récupère les informations de base de l'article (Code, Nom, Unité)."""
        sql_query = """
            SELECT 
                tu.codearticle, 
                ta.designation, 
                tu.designationunite
            FROM 
                tb_unite tu
            JOIN 
                tb_article ta ON tu.idarticle = ta.idarticle
            WHERE 
                tu.codearticle = %s;
        """
        with self.get_cursor() as cur:
            if cur:
                cur.execute(sql_query, (code_article,))
                result = cur.fetchone()
                if result:
                    return {
                        "code": result[0], 
                        "nom": result[1], 
                        "unite": result[2]
                    }
        return None

    def get_fournisseurs_article(self, code_article):
        """Récupère l'historique des commandes/livraisons pour un article donné."""
        sql_query = """
            SELECT 
                tf.nomfrs,              
                tlf.reflivfrs,          
                tc.datecom,             
                tcd.qtlivre,            
                tcd.punitcmd            
            FROM 
                tb_commandedetail tcd
            JOIN 
                tb_commande tc ON tcd.idcom = tc.idcom
            JOIN 
                tb_fournisseur tf ON tc.idfrs = tf.idfrs
            LEFT JOIN 
                tb_livraisonfrs tlf ON tlf.idcom = tc.idcom
            JOIN
                tb_unite tu ON tcd.idarticle = tu.idarticle 
            WHERE 
                tu.codearticle = %s 
            ORDER BY
                tc.datecom DESC;
        """
        
        with self.get_cursor() as cur:
            if cur:
                cur.execute(sql_query, (code_article,))
                return cur.fetchall() 
        return []

# --- 2. CLASSE PRINCIPALE CORRIGÉE (hérite de CTkFrame au lieu de CTkToplevel) ---

class PageArticleFrs(ctk.CTkFrame):
    """
    Page d'affichage des fournisseurs d'un article.
    CORRECTION: Hérite maintenant de CTkFrame pour être intégrable dans d'autres fenêtres.
    """
    def __init__(self, master, initial_idarticle=None):
        super().__init__(master)
        
        self.initial_idarticle = initial_idarticle
        self.db = DatabaseManager() 
        
        # Configuration du layout
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1) 
        
        # --- Cadre de Recherche (Row 0) ---
        self.frame_top = ctk.CTkFrame(self)
        self.frame_top.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.frame_top.columnconfigure(1, weight=1) 
        
        ctk.CTkLabel(self.frame_top, text="Code Article:").grid(row=0, column=0, padx=(10, 5), pady=10, sticky="w")
        self.entry_recherche = ctk.CTkEntry(self.frame_top, placeholder_text="Entrez le code article (ex: A001)")
        self.entry_recherche.grid(row=0, column=1, padx=5, pady=10, sticky="ew")
        
        # MODIFICATION DU BOUTON DE RECHERCHE
        # Au lieu d'appeler directement lancer_recherche, on ouvre la popup
        self.btn_recherche = ctk.CTkButton(
            self.frame_top, 
            text="🔍 Rechercher", 
            command=self.ouvrir_recherche_article 
        )
        self.btn_recherche.grid(row=0, column=2, padx=10)
        
        # --- Cadre d'Informations Article (Row 1) ---
        self.frame_info = ctk.CTkFrame(self)
        self.frame_info.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self.frame_info.columnconfigure((1, 3, 5), weight=1) 
        
        ctk.CTkLabel(self.frame_info, text="Code Article:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        ctk.CTkLabel(self.frame_info, text="Nom Article:").grid(row=0, column=2, padx=5, pady=5, sticky="w")
        ctk.CTkLabel(self.frame_info, text="Unité:").grid(row=0, column=4, padx=5, pady=5, sticky="w")

        self.lbl_code = ctk.CTkLabel(self.frame_info, text="N/A", text_color="blue")
        self.lbl_code.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        
        self.lbl_nom = ctk.CTkLabel(self.frame_info, text="N/A", text_color="blue")
        self.lbl_nom.grid(row=0, column=3, padx=5, pady=5, sticky="w")
        
        self.lbl_unite = ctk.CTkLabel(self.frame_info, text="N/A", text_color="blue")
        self.lbl_unite.grid(row=0, column=5, padx=5, pady=5, sticky="w")

        # --- Cadre du Tableau (Row 2) ---
        self.scroll_frame_tableau = ctk.CTkScrollableFrame(self, label_text="Historique des Fournisseurs")
        self.scroll_frame_tableau.grid(row=2, column=0, padx=20, pady=(10, 20), sticky="nsew")
        self.scroll_frame_tableau.columnconfigure((0, 1, 2, 3, 4), weight=1) 
        
        # Entête du tableau
        self.tableau_headers = [
            "Nom Fournisseur", "Référence", "Date", "Quantité", "Prix Unitaire"
        ]
        
        for i, header in enumerate(self.tableau_headers):
            lbl = ctk.CTkLabel(self.scroll_frame_tableau, text=header, 
                               font=ctk.CTkFont(weight="bold"), 
                               fg_color="gray50", corner_radius=5)
            lbl.grid(row=0, column=i, padx=2, pady=2, sticky="ew")

        self.data_start_row = 1
        self.afficher_donnees_tableau([])
        
        # Charger automatiquement si un ID initial est fourni
        if self.initial_idarticle:
            self.charger_article_initial()
            
    def ouvrir_recherche_article(self):
        """Ouvre une fenêtre popup pour rechercher un article"""
        fenetre = ctk.CTkToplevel(self)
        fenetre.title("Sélectionner un Article")
        fenetre.geometry("700x450")
        fenetre.grab_set() # Bloque la fenêtre principale tant que celle-ci est ouverte

        # Champ de saisie dynamique
        search_frame = ctk.CTkFrame(fenetre)
        search_frame.pack(fill="x", padx=10, pady=10)
        
        ctk.CTkLabel(search_frame, text="Filtrer :").pack(side="left", padx=5)
        entry_search = ctk.CTkEntry(search_frame, placeholder_text="Tapez le nom de l'article...")
        entry_search.pack(side="left", fill="x", expand=True, padx=5)

        # Tableau (Treeview) pour les résultats
        columns = ("code", "nom", "unite")
        tree = ttk.Treeview(fenetre, columns=columns, show="headings")
        tree.heading("code", text="Code Article")
        tree.heading("nom", text="Nom Article")
        tree.heading("unite", text="Unité")
        tree.pack(fill="both", expand=True, padx=10, pady=5)

        def actualiser_liste(event=None):
            # Effacer le tableau
            for item in tree.get_children():
                tree.delete(item)
            
            filtre = entry_search.get()
            conn = self.db.connect_db()
            if conn:
                cursor = conn.cursor()
                # Requête pour récupérer Code, Nom et Unité
                query = """
                    SELECT tu.codearticle, ta.designation, tu.designationunite 
                    FROM tb_unite tu 
                    JOIN tb_article ta ON tu.idarticle = ta.idarticle
                    WHERE ta.designation ILIKE %s OR tu.codearticle ILIKE %s
                """
                cursor.execute(query, (f'%{filtre}%', f'%{filtre}%'))
                for row in cursor.fetchall():
                    tree.insert("", "end", values=row)
                conn.close()

        def selectionner_et_fermer(event=None):
            item_sel = tree.selection()
            if item_sel:
                valeurs = tree.item(item_sel[0], "values")
                # 1. On remplit le champ de recherche principal avec le code
                self.entry_recherche.delete(0, "end")
                self.entry_recherche.insert(0, valeurs[0])
                
                # 2. On met à jour les labels en bas
                self.lbl_code.configure(text=f"Code: {valeurs[0]}")
                self.lbl_nom.configure(text=f"Article: {valeurs[1]}")
                self.lbl_unite.configure(text=f"Unité: {valeurs[2]}")
                
                # 3. On lance la recherche de l'historique fournisseurs
                self.lancer_recherche()
                fenetre.destroy()

        # Liaisons événements
        entry_search.bind("<KeyRelease>", actualiser_liste)
        tree.bind("<Double-Button-1>", selectionner_et_fermer)
        
        actualiser_liste() # Chargement initial

    def charger_article_initial(self):
        """Charge automatiquement les données si un ID article initial est fourni."""
        if not self.initial_idarticle:
            return
            
        # Option 1: Afficher l'ID dans les labels sans rechercher
        self.lbl_code.configure(text=f"ID Article: {self.initial_idarticle}")
        self.lbl_nom.configure(text="Veuillez entrer le code article pour rechercher")
        self.lbl_unite.configure(text="")
        
        # Le champ de recherche reste vide pour que l'utilisateur entre le code manuellement

    def lancer_recherche(self):
        """Lance la recherche et met à jour l'interface."""
        code_article = self.entry_recherche.get().strip().upper()
        
        if not code_article:
            messagebox.showwarning("Alerte", "Veuillez entrer un code article pour la recherche.")
            return

        info_article = self.db.get_article_info(code_article)
        
        if info_article:
            self.lbl_code.configure(text=info_article["code"])
            self.lbl_nom.configure(text=info_article["nom"])
            self.lbl_unite.configure(text=info_article["unite"])
            
            donnees_fournisseurs = self.db.get_fournisseurs_article(code_article)
            self.afficher_donnees_tableau(donnees_fournisseurs)
            
            if not donnees_fournisseurs:
                 messagebox.showinfo("Résultat", f"L'article {code_article} n'a pas d'historique fournisseur trouvé.")
                
        else:
            messagebox.showerror("Non trouvé", f"Le code article '{code_article}' n'a pas été trouvé ou il y a une erreur de base de données.")
            self.lbl_code.configure(text="N/A")
            self.lbl_nom.configure(text="N/A")
            self.lbl_unite.configure(text="N/A")
            self.afficher_donnees_tableau([])

    def afficher_donnees_tableau(self, donnees):
        """Efface et affiche les nouvelles lignes de données dans le tableau simulé avec formatage des nombres."""
        
        for widget in self.scroll_frame_tableau.winfo_children():
            grid_info = widget.grid_info()
            if grid_info and int(grid_info["row"]) >= self.data_start_row:
                widget.destroy()

        if not donnees:
            lbl_no_data = ctk.CTkLabel(self.scroll_frame_tableau, 
                                       text="Aucune donnée fournisseur historique trouvée pour cet article.", 
                                       text_color="gray")
            lbl_no_data.grid(row=self.data_start_row, column=0, columnspan=len(self.tableau_headers), padx=5, pady=10)
            return
            
        for i, row_data in enumerate(donnees):
            for j, cell_data in enumerate(row_data):
                text_display = str(cell_data)
                cell_anchor = "w" 
                
                header = self.tableau_headers[j]
                
                # --- Formatage des nombres ---
                if header == "Prix Unitaire":
                    if cell_data is not None:
                        try:
                            text_display = f"{float(cell_data):_.2f} Ar".replace('.', ',').replace('_', ' ')
                            cell_anchor = "e"
                        except (ValueError, TypeError):
                             text_display = "N/A"
                    else:
                        text_display = "N/A"
                        
                elif header == "Quantité":
                    if cell_data is not None:
                        try:
                            text_display = f"{int(cell_data):_}".replace('_', ' ')
                            cell_anchor = "e"
                        except (ValueError, TypeError):
                            text_display = "N/A"
                    else:
                        text_display = "N/A"
                
                # --- Formatage de la date ---
                elif header == "Date":
                    try:
                        text_display = cell_data.strftime("%Y-%m-%d") if cell_data else "N/A"
                    except AttributeError:
                        text_display = str(cell_data)
                
                # --- Création du Label ---
                lbl = ctk.CTkLabel(self.scroll_frame_tableau, text=text_display, anchor=cell_anchor)
                lbl.grid(row=i + self.data_start_row, column=j, padx=2, pady=1, sticky="ew")
                
                # Appliquer une couleur de fond alternée
                if i % 2 == 0:
                     lbl.configure(fg_color=("gray85", "gray17")) 
                else:
                     lbl.configure(fg_color=("gray90", "gray12")) 


# --- 3. CLASSE POPUP (pour utilisation standalone) ---

class PageArticleFrsPopup(ctk.CTkToplevel):
    """
    Version popup de PageArticleFrs pour utilisation en tant que fenêtre indépendante.
    """
    def __init__(self, master, initial_idarticle=None):
        super().__init__(master)
        self.title("Fournisseurs par Article")
        self.geometry("850x600")
        self.transient(master)
        
        # Configuration du layout
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        # Intégrer PageArticleFrs comme contenu principal
        self.page_content = PageArticleFrs(self, initial_idarticle=initial_idarticle)
        self.page_content.grid(row=0, column=0, sticky="nsew")


# --- 4. EXÉCUTION ---

if __name__ == "__main__":
    app = ctk.CTk()
    app.withdraw()
    
    # Utiliser la version Popup pour le test standalone
    page_article_frs = PageArticleFrsPopup(app, initial_idarticle="2")
    
    app.mainloop()