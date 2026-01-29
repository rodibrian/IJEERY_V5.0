import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox
import psycopg2
import json
from datetime import datetime
from tkcalendar import DateEntry # Nécessaire pour PageArticleMouvement

try:
    from page_prixListe import PagePrixListe
    PRIX_LISTE_AVAILABLE = True
    print("✓ PagePrixListe chargée avec succès")
except ImportError as e:
    print(f"ATTENTION: Erreur lors de l'import de page_prixListe: {e}")
    PRIX_LISTE_AVAILABLE = False
    PagePrixListe = None
    
try:
    from page_articleFrs import PageArticleFrs
    REAL_PAGES_AVAILABLE = True
    print("✓ PageArticleFrs chargée avec succès")
except ImportError as e:
    print(f"ATTENTION: Erreur lors de l'import de page_articleFrs: {e}")
    REAL_PAGES_AVAILABLE = False
    PageArticleFrs = None

# ==============================================================================
# INTÉGRATION DE LA CLASSE DE MOUVEMENT (PageArticleMouvement)
# ==============================================================================

class RealPageMouvement(ctk.CTkFrame):
    """
    Intégration de la classe PageArticleMouvement depuis page_articleMouvement.py.
    Elle est renommée RealPageMouvement ici et sera utilisée comme PageMouvement.
    """
    def __init__(self, parent, db_connector=None, initial_idarticle=None):
        super().__init__(parent)
        
        # Stocker l'ID article initial s'il est fourni
        self.initial_idarticle = initial_idarticle
        
        # Configuration de la grille
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        
        # Variable pour l'article sélectionné
        self.selected_article_code = None
        self.selected_article_name = None
        self.selected_unite_code = None  # Ajout pour stocker l'unité sélectionnée
        
        # Créer l'interface
        self.create_widgets()
        
        # Charger les données initiales
        self.load_magasins()
        self.load_mouvements()
    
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
    
    def formater_nombre(self, nombre):
        """Formate un nombre avec séparateur de milliers (1 000,00)"""
        try:
            nombre = float(nombre)
            partie_entiere = int(nombre)
            partie_decimale = abs(nombre - partie_entiere)
        
            # Formater la partie entière avec des espaces comme séparateurs
            str_entiere = f"{partie_entiere:,}".replace(',', ' ')
            str_decimale = f"{partie_decimale:.2f}".split('.')[1]
        
            return f"{str_entiere},{str_decimale}"
        except:
            return "0,00"
    
    def get_unite_hierarchy(self, conn, idarticle):
        """
        Récupère la hiérarchie complète des unités pour un article
        """
        cursor = conn.cursor()
        cursor.execute("""
            SELECT idunite, niveau, COALESCE(qtunite, 1) as qtunite, designationunite, codearticle
            FROM tb_unite
            WHERE idarticle = %s
            ORDER BY niveau ASC
        """, (idarticle,))
    
        unites = {}
        for row in cursor.fetchall():
            idunite, niveau, qtunite, designation, codearticle = row
            unites[idunite] = {
                'niveau': niveau,
                'qtunite': qtunite,
                'designation': designation,
                'codearticle': codearticle
            }
        cursor.close()
        return unites
    
    def calculer_facteurs_conversion(self, unites_hierarchy):
        """
        Calcule les facteurs de conversion vers l'unité de base
        MÊME LOGIQUE que dans page_stock.py
        Retourne: {idunite: facteur_vers_base}
        """
        if not unites_hierarchy:
            return {}
    
        # Trouver l'unité de base (niveau le plus bas = niveau 0)
        unite_base = min(unites_hierarchy.items(), key=lambda x: x[1]['niveau'])
        idunite_base = unite_base[0]
    
        # Initialiser les facteurs
        facteurs = {idunite_base: 1.0}
    
        # Trier les unités par niveau croissant
        unites_triees = sorted(unites_hierarchy.items(), key=lambda x: x[1]['niveau'])
    
        # Calculer les facteurs cumulatifs
        facteur_cumul = 1.0
        for i, (idunite, info) in enumerate(unites_triees):
            if i == 0:
                # Unité de base (niveau 0)
                facteurs[idunite] = 1.0
            else:
                # Multiplier par qtunite
                facteur_cumul *= info['qtunite']
                facteurs[idunite] = facteur_cumul
    
        return facteurs
    
    def convert_to_unite_cible(self, quantity, from_unite, to_unite, facteurs_conversion):
        """
        Convertit une quantité de from_unite vers to_unite
        """
        if from_unite == to_unite:
            return quantity
    
        if from_unite not in facteurs_conversion or to_unite not in facteurs_conversion:
            return 0
    
        # Convertir vers l'unité de base puis vers l'unité cible
        qte_en_base = quantity * facteurs_conversion[from_unite]
        qte_en_cible = qte_en_base / facteurs_conversion[to_unite]
    
        return qte_en_cible
    
    def convert_quantity(self, quantity, from_unite, to_unite, unites_hierarchy):
        """
        Convertit une quantité d'une unité à une autre
        Le niveau le plus élevé est celui avec la valeur la plus grande (ex: 2 > 1 > 0)
        qtunite indique combien d'unités de ce niveau font 1 unité du niveau supérieur
        Exemple: niveau 1 (Paquet) qtunite=12 signifie 12 Paquets = 1 unité niveau 2 (Carton)
        """
        if from_unite == to_unite:
            return quantity
        
        from_info = unites_hierarchy.get(from_unite)
        to_info = unites_hierarchy.get(to_unite)
        
        if not from_info or not to_info:
            return 0
        
        from_niveau = from_info['niveau']
        to_niveau = to_info['niveau']
        
        result_quantity = quantity
        
        # Si on monte de niveau (vers niveau plus élevé) : DIVISER
        # Si on descend de niveau (vers niveau plus bas) : MULTIPLIER
        
        if from_niveau < to_niveau:
            # Monter : diviser par qtunite de chaque niveau
            for niveau in range(from_niveau + 1, to_niveau + 1):
                for idunite, info in unites_hierarchy.items():
                    if info['niveau'] == niveau:
                        if info['qtunite'] and info['qtunite'] > 0:
                            result_quantity /= info['qtunite']
                        break
        
        elif from_niveau > to_niveau:
            # Descendre : multiplier par qtunite de chaque niveau
            for niveau in range(from_niveau, to_niveau, -1):
                for idunite, info in unites_hierarchy.items():
                    if info['niveau'] == niveau:
                        if info['qtunite'] and info['qtunite'] > 0:
                            result_quantity *= info['qtunite']
                        break
        
        return result_quantity
    
    def create_widgets(self):
        """Créer tous les widgets de l'interface"""
        
        # Frame supérieur pour les filtres
        filter_frame = ctk.CTkFrame(self)
        filter_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        filter_frame.grid_columnconfigure((0,1,2,3,4), weight=1)
        
        # Date début
        ctk.CTkLabel(filter_frame, text="Date début:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.date_debut = DateEntry(filter_frame, width=15, background='darkblue',
                                     foreground='white', borderwidth=2, date_pattern='dd/mm/yyyy')
        self.date_debut.grid(row=1, column=0, padx=5, pady=5, sticky="ew")
        
        # Date fin
        ctk.CTkLabel(filter_frame, text="Date fin:").grid(row=0, column=1, padx=5, pady=5, sticky="w")
        self.date_fin = DateEntry(filter_frame, width=15, background='darkblue',
                                   foreground='white', borderwidth=2, date_pattern='dd/mm/yyyy')
        self.date_fin.grid(row=1, column=1, padx=5, pady=5, sticky="ew")
        
        # Bouton de sélection d'article
        ctk.CTkLabel(filter_frame, text="Article:").grid(row=0, column=2, padx=5, pady=5, sticky="w")
        article_frame = ctk.CTkFrame(filter_frame)
        article_frame.grid(row=1, column=2, padx=5, pady=5, sticky="ew")
        article_frame.grid_columnconfigure(0, weight=1)
        
        self.entry_article = ctk.CTkEntry(article_frame, placeholder_text="Sélectionner un article", state="readonly")
        self.entry_article.grid(row=0, column=0, padx=(0, 5), sticky="ew")
        
        btn_select_article = ctk.CTkButton(article_frame, text="...", width=40, 
                                           command=self.open_article_selection)
        btn_select_article.grid(row=0, column=1)
        
        # Bouton pour effacer la sélection
        btn_clear_article = ctk.CTkButton(article_frame, text="✕", width=40,
                                         command=self.clear_article_selection,
                                         fg_color="#d32f2f", hover_color="#b71c1c")
        btn_clear_article.grid(row=0, column=2, padx=(5, 0))
        
        # ComboBox Type de document
        ctk.CTkLabel(filter_frame, text="Type de document:").grid(row=0, column=3, padx=5, pady=5, sticky="w")
        self.combo_type_doc = ctk.CTkComboBox(filter_frame, 
                                               values=["Tous", "Facture", "Bon de Réception", 
                                                      "Bon de sortie", "Avoir", "Bon de transfert"],
                                               state="readonly")
        self.combo_type_doc.set("Tous")
        self.combo_type_doc.grid(row=1, column=3, padx=5, pady=5, sticky="ew")
        
        # ComboBox Magasin
        ctk.CTkLabel(filter_frame, text="Magasin:").grid(row=0, column=4, padx=5, pady=5, sticky="w")
        self.combo_magasin = ctk.CTkComboBox(filter_frame, values=["Tous"], state="readonly")
        self.combo_magasin.set("Tous")
        self.combo_magasin.grid(row=1, column=4, padx=5, pady=5, sticky="ew")
        
        # Bouton de recherche
        btn_rechercher = ctk.CTkButton(filter_frame, text="Rechercher", 
                                        command=self.load_mouvements, width=120)
        btn_rechercher.grid(row=1, column=5, padx=10, pady=5)
        
        # Frame pour le tableau
        table_frame = ctk.CTkFrame(self)
        table_frame.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(0, weight=1)
        
        # Scrollbars
        scrollbar_y = ttk.Scrollbar(table_frame, orient="vertical")
        scrollbar_y.grid(row=0, column=1, sticky="ns")
        
        scrollbar_x = ttk.Scrollbar(table_frame, orient="horizontal")
        scrollbar_x.grid(row=1, column=0, sticky="ew")
        
        # Treeview pour le tableau - AJOUT DE LA COLONNE UNITÉ
        columns = ("DATE", "REFERENCE", "TYPE", "UNITE", "ENTREE", "SORTIE", "SOLDE", "MAGASIN", "USER")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings",
                                 yscrollcommand=scrollbar_y.set,
                                 xscrollcommand=scrollbar_x.set)
        
        scrollbar_y.config(command=self.tree.yview)
        scrollbar_x.config(command=self.tree.xview)
        
        # Configuration des colonnes
        self.tree.heading("DATE", text="DATE")
        self.tree.heading("REFERENCE", text="RÉFÉRENCE")
        self.tree.heading("TYPE", text="TYPE")
        self.tree.heading("UNITE", text="UNITÉ")
        self.tree.heading("ENTREE", text="ENTRÉE")
        self.tree.heading("SORTIE", text="SORTIE")
        self.tree.heading("SOLDE", text="SOLDE")
        self.tree.heading("MAGASIN", text="MAGASIN")
        self.tree.heading("USER", text="UTILISATEUR")
        
        self.tree.column("DATE", width=120, anchor="center")
        self.tree.column("REFERENCE", width=150, anchor="center")
        self.tree.column("TYPE", width=150, anchor="center")
        self.tree.column("UNITE", width=120, anchor="center")
        self.tree.column("ENTREE", width=100, anchor="center")
        self.tree.column("SORTIE", width=100, anchor="center")
        self.tree.column("SOLDE", width=100, anchor="center")
        self.tree.column("MAGASIN", width=150, anchor="center")
        self.tree.column("USER", width=120, anchor="center")
        
        self.tree.grid(row=0, column=0, sticky="nsew")
        
        # Style pour le Treeview
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="#2b2b2b", foreground="white", 
                       fieldbackground="#2b2b2b", borderwidth=0)
        style.map('Treeview', background=[('selected', '#1f538d')])
        
        # Style pour les lignes d'en-tête et de séparation
        self.tree.tag_configure('header', background='#1a472a', font=('Arial', 10, 'bold'))
        self.tree.tag_configure('separator', background='#1a1a1a')
        
        # Frame inférieur pour le total
        info_frame = ctk.CTkFrame(self)
        info_frame.grid(row=2, column=0, padx=10, pady=10, sticky="ew")
        
        self.label_total = ctk.CTkLabel(info_frame, text="Nombre total de documents: 0", 
                                         font=("Arial", 12, "bold"))
        self.label_total.pack(pady=5)
    
    def open_article_selection(self):
        """Ouvrir la fenêtre de sélection d'article"""
        selection_window = ctk.CTkToplevel(self)
        selection_window.title("Sélection d'article")
        selection_window.geometry("1000x600")
        selection_window.transient(self)
        selection_window.grab_set()
        
        main_frame = ctk.CTkFrame(selection_window)
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        titre = ctk.CTkLabel(main_frame, text="Sélectionner un article", 
                             font=ctk.CTkFont(size=16, weight="bold"))
        titre.pack(pady=(0, 10))
        
        search_frame = ctk.CTkFrame(main_frame)
        search_frame.pack(fill="x", padx=5, pady=5)
        
        ctk.CTkLabel(search_frame, text="🔍 Rechercher:").pack(side="left", padx=5)
        search_entry = ctk.CTkEntry(search_frame, placeholder_text="Code, désignation ou unité...", width=300)
        search_entry.pack(side="left", padx=5, fill="x", expand=True)
        
        tree_frame = ctk.CTkFrame(main_frame)
        tree_frame.pack(fill="both", expand=True, pady=10)
        
        # Afficher tous les codes articles avec leurs unités
        columns = ("IdArticle", "IdUnite", "Code", "Désignation", "Unité")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=15)
        
        tree.heading("IdArticle", text="IdArticle")
        tree.heading("IdUnite", text="IdUnite")
        tree.heading("Code", text="Code")
        tree.heading("Désignation", text="Désignation")
        tree.heading("Unité", text="Unité")
        
        tree.column("IdArticle", width=0, stretch=False)
        tree.column("IdUnite", width=0, stretch=False)
        tree.column("Code", width=120, anchor="w")
        tree.column("Désignation", width=400, anchor="w")
        tree.column("Unité", width=150, anchor="w")
        
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        label_count = ctk.CTkLabel(main_frame, text="Nombre d'articles : 0")
        label_count.pack(pady=5)
        
        def charger_articles(terme_recherche=""):
            for item in tree.get_children():
                tree.delete(item)
            
            conn = self.connect_db()
            if not conn:
                return
            
            try:
                cursor = conn.cursor()
                # Afficher TOUS les codes articles (toutes les unités)
                sql = """
                    SELECT
                        a.idarticle,
                        u.idunite,
                        LPAD(u.codearticle::TEXT, 10, '0') as code,
                        a.designation,
                        u.designationunite,
                        u.niveau
                    FROM tb_article a
                    INNER JOIN tb_unite u ON a.idarticle = u.idarticle
                    WHERE a.deleted = 0
                      AND u.codearticle IS NOT NULL
                      AND (LOWER(a.designation) LIKE LOWER(%s) 
                           OR LPAD(u.codearticle::TEXT, 10, '0') LIKE LOWER(%s)
                           OR LOWER(u.designationunite) LIKE LOWER(%s))
                    ORDER BY a.designation, u.niveau DESC, u.codearticle
                """
                
                terme = f"%{terme_recherche.strip()}%"
                cursor.execute(sql, (terme, terme, terme))
                resultats = cursor.fetchall()
                
                count = 0
                for row in resultats:
                    idarticle, idunite, code, designation, unite, niveau = row
                    tree.insert('', 'end', values=(idarticle, idunite, code, designation, unite))
                    count += 1
                
                label_count.configure(text=f"Nombre de lignes : {count}")
                
            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur lors du chargement des articles: {str(e)}")
            finally:
                if 'cursor' in locals() and cursor:
                    cursor.close()
                if conn:
                    conn.close()
        
        def rechercher(*args):
            charger_articles(search_entry.get())
        
        search_entry.bind('<KeyRelease>', rechercher)
        
        def valider_selection():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("Attention", "Veuillez sélectionner un article")
                return
            
            values = tree.item(selection[0])['values']
            
            # Stocker l'IDARTICLE et l'IDUNITE sélectionnés
            self.selected_article_code = str(values[0])  # IDARTICLE
            self.selected_unite_code = str(values[1])     # IDUNITE sélectionné
            self.selected_article_name = str(values[3])   # Désignation
            
            self.entry_article.configure(state="normal")
            self.entry_article.delete(0, "end")
            
            # Afficher: Code - Désignation (Unité)
            display_text = f"{values[2]} - {self.selected_article_name} ({values[4]})"
            self.entry_article.insert(0, display_text)
            self.entry_article.configure(state="readonly")
            
            selection_window.destroy()
        
        tree.bind('<Double-Button-1>', lambda e: valider_selection())
        
        btn_frame = ctk.CTkFrame(main_frame)
        btn_frame.pack(fill="x", pady=5)
        
        btn_annuler = ctk.CTkButton(btn_frame, text="✖ Annuler", 
                                    command=selection_window.destroy,
                                    fg_color="#d32f2f", hover_color="#b71c1c")
        btn_annuler.pack(side="left", padx=5)
        
        btn_valider = ctk.CTkButton(btn_frame, text="✓ Valider", 
                                    command=valider_selection,
                                    fg_color="#2e7d32", hover_color="#1b5e20")
        btn_valider.pack(side="right", padx=5)
        
        charger_articles()
    
    def clear_article_selection(self):
        """Effacer la sélection d'article"""
        self.selected_article_code = None
        self.selected_article_name = None
        self.selected_unite_code = None
        self.entry_article.configure(state="normal")
        self.entry_article.delete(0, "end")
        self.entry_article.configure(state="readonly")
    
    def load_magasins(self):
        """Charger la liste des magasins depuis la base de données"""
        conn = self.connect_db()
        if not conn:
            return
        
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT idmag, designationmag FROM tb_magasin ORDER BY designationmag")
            magasins = cursor.fetchall()
            
            magasin_list = ["Tous"] + [f"{mag[0]} - {mag[1]}" for mag in magasins]
            self.combo_magasin.configure(values=magasin_list)
            
            cursor.close()
        except psycopg2.Error as err:
            messagebox.showerror("Erreur", f"Erreur lors du chargement des magasins: {err}")
        finally:
            conn.close()
    
    def load_mouvements(self):
        """Charger les mouvements d'articles selon les filtres"""
        conn = self.connect_db()
        if not conn:
            return
        
        try:
            # Vider le tableau
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            cursor = conn.cursor()
            
            # Récupérer les paramètres de filtre
            date_debut = self.date_debut.get_date().strftime('%Y-%m-%d')
            date_fin = self.date_fin.get_date().strftime('%Y-%m-%d')
            type_doc = self.combo_type_doc.get()
            magasin = self.combo_magasin.get()
            
            # Extraire l'ID du magasin si sélectionné
            idmag = None
            if magasin != "Tous":
                idmag = magasin.split(" - ")[0]
            
            # Récupérer la hiérarchie des unités si un article est sélectionné
            unites_hierarchy = {}
            if self.selected_article_code:
                unites_hierarchy = self.get_unite_hierarchy(conn, int(self.selected_article_code))
            
                       
            mouvements = []
            
            # RequÃªte pour les Factures (Ventes)
            if type_doc in ["Tous", "Facture"]:
                query_vente = """
                    SELECT 
                        COALESCE(v.dateregistre) as date,
                        v.refvente as reference,
                        'Facture' as type,
                        0 as entree,
                        vd.qtvente as sortie,
                        m.designationmag as magasin,
                        u.username,
                        vd.idunite,
                        a.idarticle
                    FROM tb_vente v
                    INNER JOIN tb_ventedetail vd ON v.id = vd.idvente
                    INNER JOIN tb_unite un ON vd.idunite = un.idunite
                    INNER JOIN tb_article a ON un.idarticle = a.idarticle
                    LEFT JOIN tb_magasin m ON vd.idmag = m.idmag
                    LEFT JOIN tb_users u ON v.iduser = u.iduser
                    WHERE COALESCE(v.dateregistre) BETWEEN %s AND %s
                """
                params = [date_debut, date_fin]
                
                if self.selected_article_code:
                    query_vente += " AND a.idarticle = %s"
                    params.append(int(self.selected_article_code))
                
                if idmag:
                    query_vente += " AND vd.idmag = %s"
                    params.append(idmag)
                
                cursor.execute(query_vente, params)
                resultats_vente = cursor.fetchall()
                mouvements.extend(resultats_vente)
            
            # RequÃªte pour les Bons de RÃ©ception
            if type_doc in ["Tous", "Bon de RÃ©ception"]:
                query_livraison = """
                    SELECT 
                        COALESCE(l.dateregistre) as date,
                        l.reflivfrs as reference,
                        'Bon de RÃ©ception' as type,
                        l.qtlivrefrs as entree,
                        0 as sortie,
                        m.designationmag as magasin,
                        u.username,
                        l.idunite,
                        a.idarticle
                    FROM tb_livraisonfrs l
                    INNER JOIN tb_unite un ON l.idunite = un.idunite
                    INNER JOIN tb_article a ON un.idarticle = a.idarticle
                    LEFT JOIN tb_magasin m ON l.idmag = m.idmag
                    LEFT JOIN tb_users u ON l.iduser = u.iduser
                    WHERE COALESCE(l.dateregistre) BETWEEN %s AND %s
                """
                params = [date_debut, date_fin]
                
                if self.selected_article_code:
                    query_livraison += " AND a.idarticle = %s"
                    params.append(int(self.selected_article_code))
                
                if idmag:
                    query_livraison += " AND l.idmag = %s"
                    params.append(idmag)
                
                cursor.execute(query_livraison, params)
                resultats_livraison = cursor.fetchall()
                mouvements.extend(resultats_livraison)
            
            # RequÃªte pour les Bons de sortie
            if type_doc in ["Tous", "Bon de sortie"]:
                query_sortie = """
                    SELECT 
                        COALESCE(s.dateregistre) as date,
                        s.refsortie as reference,
                        'Bon de sortie' as type,
                        0 as entree,
                        sd.qtsortie as sortie,
                        m.designationmag as magasin,
                        u.username,
                        sd.idunite,
                        a.idarticle
                    FROM tb_sortie s
                    INNER JOIN tb_sortiedetail sd ON s.id = sd.idsortie
                    INNER JOIN tb_unite un ON sd.idunite = un.idunite
                    INNER JOIN tb_article a ON un.idarticle = a.idarticle
                    LEFT JOIN tb_magasin m ON sd.idmag = m.idmag
                    LEFT JOIN tb_users u ON s.iduser = u.iduser
                    WHERE COALESCE(s.dateregistre) BETWEEN %s AND %s
                """
                params = [date_debut, date_fin]
                
                if self.selected_article_code:
                    query_sortie += " AND a.idarticle = %s"
                    params.append(int(self.selected_article_code))
                
                if idmag:
                    query_sortie += " AND sd.idmag = %s"
                    params.append(idmag)
                
                cursor.execute(query_sortie, params)
                resultats_sortie = cursor.fetchall()
                mouvements.extend(resultats_sortie)
            
            # RequÃªte pour les Avoirs
            if type_doc in ["Tous", "Avoir"]:
                query_avoir = """
                    SELECT 
                        a.dateavoir as date,
                        a.refavoir as reference,
                        'Avoir' as type,
                        ad.qtavoir as entree,
                        0 as sortie,
                        m.designationmag as magasin,
                        u.username,
                        ad.idunite,
                        ar.idarticle
                    FROM tb_avoir a
                    INNER JOIN tb_avoirdetail ad ON a.id = ad.idavoir
                    INNER JOIN tb_unite un ON ad.idunite = un.idunite
                    INNER JOIN tb_article ar ON un.idarticle = ar.idarticle
                    LEFT JOIN tb_magasin m ON ad.idmag = m.idmag
                    LEFT JOIN tb_users u ON a.iduser = u.iduser
                    WHERE a.dateavoir BETWEEN %s AND %s
                """
                params = [date_debut, date_fin]
                
                if self.selected_article_code:
                    query_avoir += " AND ar.idarticle = %s"
                    params.append(int(self.selected_article_code))
                
                if idmag:
                    query_avoir += " AND ad.idmag = %s"
                    params.append(idmag)
                
                cursor.execute(query_avoir, params)
                resultats_avoir = cursor.fetchall()
                mouvements.extend(resultats_avoir)
            
            # RequÃªte pour les Bons de transfert (Sortie + EntrÃ©e)
            if type_doc in ["Tous", "Bon de transfert"]:
                try:
                    # RequÃªte pour SORTIE (depuis le magasin source)
                    query_sortie = """
                        SELECT 
                            t.dateregistre AS date,
                            t.reftransfert AS reference,
                            'Bon de transfert (Sortie)' AS type,
                            0 AS entree,
                            td.qttransfert AS sortie,
                            m1.designationmag AS magasin,
                            usr.username,
                            td.idunite,
                            a.idarticle
                        FROM tb_transfert t
                        INNER JOIN tb_transfertdetail td ON t.idtransfert = td.idtransfert
                        INNER JOIN tb_unite u1 ON td.idunite = u1.idunite
                        INNER JOIN tb_article a ON u1.idarticle = a.idarticle
                        LEFT JOIN tb_magasin m1 ON td.idmagsortie = m1.idmag
                        LEFT JOIN tb_users usr ON t.iduser = usr.iduser
                        WHERE DATE(t.dateregistre) BETWEEN %s AND %s
                        AND t.deleted = 0
                        AND td.deleted = 0
                    """
        
                    params_sortie = [date_debut, date_fin]
        
                    if self.selected_article_code:
                        query_sortie += " AND a.idarticle = %s"
                        params_sortie.append(int(self.selected_article_code))
        
                    if idmag:
                        query_sortie += " AND td.idmagsortie = %s"
                        params_sortie.append(idmag)
        
                    cursor.execute(query_sortie, params_sortie)
                    resultats_sortie = cursor.fetchall()
        
                    # RequÃªte pour ENTRÃ‰E (vers le magasin destination)
                    query_entree = """
                        SELECT 
                            t.dateregistre AS date,
                            t.reftransfert AS reference,
                            'Bon de transfert (EntrÃ©e)' AS type,
                            td.qttransfert AS entree,
                            0 AS sortie,
                            m2.designationmag AS magasin,
                            usr.username,
                            td.idunite,
                            a.idarticle
                        FROM tb_transfert t
                        INNER JOIN tb_transfertdetail td ON t.idtransfert = td.idtransfert
                        INNER JOIN tb_unite u1 ON td.idunite = u1.idunite
                        INNER JOIN tb_article a ON u1.idarticle = a.idarticle
                        LEFT JOIN tb_magasin m2 ON td.idmagentree = m2.idmag
                        LEFT JOIN tb_users usr ON t.iduser = usr.iduser
                        WHERE DATE(t.dateregistre) BETWEEN %s AND %s
                        AND t.deleted = 0
                        AND td.deleted = 0
                    """
        
                    params_entree = [date_debut, date_fin]
        
                    if self.selected_article_code:
                        query_entree += " AND a.idarticle = %s"
                        params_entree.append(int(self.selected_article_code))
        
                    if idmag:
                        query_entree += " AND td.idmagentree = %s"
                        params_entree.append(idmag)
        
                    cursor.execute(query_entree, params_entree)
                    resultats_entree = cursor.fetchall()
        
                    # Combiner les rÃ©sultats
                    mouvements.extend(resultats_sortie)
                    mouvements.extend(resultats_entree)
        
                except Exception as e:
                    print(f"ERREUR dans requÃªte transfert: {str(e)}")
                    import traceback
                    traceback.print_exc()
                    messagebox.showerror("Erreur Transfert", f"Erreur lors de la rÃ©cupÃ©ration des transferts: {str(e)}")

            # Trier les mouvements par date
            mouvements.sort(key=lambda x: x[0] if x[0] else datetime.min)
            
            # Si un article EST sélectionné, propager les mouvements à TOUTES les unités
            if self.selected_article_code:
                # Calculer les facteurs de conversion
                facteurs_conversion = self.calculer_facteurs_conversion(unites_hierarchy)
                
                # Récupérer TOUTES les unités de cet article
                cursor.execute("""
                    SELECT idunite, designationunite, niveau, codearticle
                    FROM tb_unite
                    WHERE idarticle = %s
                    ORDER BY niveau DESC
                """, (int(self.selected_article_code),))
                toutes_unites = cursor.fetchall()
                
                # Si une unité spécifique est sélectionnée, afficher seulement cette unité
                if self.selected_unite_code:
                    unites_a_afficher = [(int(self.selected_unite_code), 
                                         next((u[1] for u in toutes_unites if u[0] == int(self.selected_unite_code)), ""),
                                         next((u[2] for u in toutes_unites if u[0] == int(self.selected_unite_code)), 0),
                                         next((u[3] for u in toutes_unites if u[0] == int(self.selected_unite_code)), ""))]
                else:
                    # Sinon, afficher TOUTES les unités
                    unites_a_afficher = toutes_unites
                
                # Pour chaque unité à afficher
                for idunite_cible, unite_display, niveau_cible, code_cible in unites_a_afficher:
                    # Ajouter une ligne d'en-tête pour identifier l'unité
                    if not self.selected_unite_code:  # Seulement si on affiche toutes les unités
                        code_padded = str(code_cible).zfill(10) if code_cible else ""
                        self.tree.insert("", "end", values=(
                            "",
                            f"=== CODE: {code_padded} ===",
                            f"=== {unite_display} ===",
                            unite_display,
                            "",
                            "",
                            "",
                            "",
                            ""
                        ), tags=('header',))
                    
                    solde_cumule = 0
                    for mouv in mouvements:
                        date_format = mouv[0].strftime('%d/%m/%Y') if mouv[0] else ""
                        reference = mouv[1] or ""
                        type_doc_display = mouv[2] or ""
                        entree_originale = float(mouv[3]) if mouv[3] else 0
                        sortie_originale = float(mouv[4]) if mouv[4] else 0
                        magasin_display = mouv[5] or ""
                        username = mouv[6] or ""
                        idunite_source = mouv[7]
                        
                        # CONVERSION vers l'unité cible
                        entree_convertie = self.convert_to_unite_cible(
                            entree_originale, 
                            idunite_source, 
                            idunite_cible, 
                            facteurs_conversion
                        )
                        
                        sortie_convertie = self.convert_to_unite_cible(
                            sortie_originale, 
                            idunite_source, 
                            idunite_cible, 
                            facteurs_conversion
                        )
                        
                        # Calculer le solde cumulé avec les valeurs converties
                        solde_cumule += entree_convertie - sortie_convertie
                        
                        # Insérer dans le treeview
                        self.tree.insert("", "end", values=(
                            date_format,
                            reference,
                            type_doc_display,
                            unite_display,
                            self.formater_nombre(entree_convertie),
                            self.formater_nombre(sortie_convertie),
                            self.formater_nombre(solde_cumule),
                            magasin_display,
                            username
                        ))
                    
                    # Ligne de séparation entre les unités
                    if not self.selected_unite_code and idunite_cible != unites_a_afficher[-1][0]:
                        self.tree.insert("", "end", values=("", "", "", "", "", "", "", "", ""), tags=('separator',))
                
                # Compter le nombre total de mouvements (sans les lignes d'en-tête)
                nb_mouvements = len(mouvements)
                nb_unites = len(unites_a_afficher)
                self.label_total.configure(
                    text=f"Nombre total de documents: {nb_mouvements} | Affiché pour {nb_unites} unité(s)"
                )
            
            else:
                # Affichage normal sans conversion (pas d'article sélectionné)
                solde_cumule = 0
                for mouv in mouvements:
                    date_format = mouv[0].strftime('%d/%m/%Y') if mouv[0] else ""
                    reference = mouv[1] or ""
                    type_doc_display = mouv[2] or ""
                    entree = float(mouv[3]) if mouv[3] else 0
                    sortie = float(mouv[4]) if mouv[4] else 0
                    magasin_display = mouv[5] or ""
                    username = mouv[6] or ""
                    
                    # Récupérer la désignation de l'unité
                    idunite = mouv[7]
                    cursor.execute("SELECT designationunite FROM tb_unite WHERE idunite = %s", (idunite,))
                    result = cursor.fetchone()
                    unite_display = result[0] if result else ""
                    
                    solde_cumule += entree - sortie
                    
                    self.tree.insert("", "end", values=(
                        date_format,
                        reference,
                        type_doc_display,
                        unite_display,
                        self.formater_nombre(entree),
                        self.formater_nombre(sortie),
                        self.formater_nombre(solde_cumule),
                        magasin_display,
                        username
                    ))
                
                self.label_total.configure(text=f"Nombre total de documents: {len(mouvements)}")
            
            cursor.close()
            
        except psycopg2.Error as err:
            messagebox.showerror("Erreur", f"Erreur lors du chargement des mouvements: {err}")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur inattendue: {str(e)}")
        finally:
            conn.close()

# ==============================================================================
# FIN DE L'INTÉGRATION DE LA CLASSE DE MOUVEMENT
# ==============================================================================


# Importation des classes de page avec leurs DBConnectors respectifs
try:
    # Tente d'importer PageUnite depuis le fichier page_unite.py
    # Assurez-vous que page_unite.py est dans le même répertoire.
    from page_unite import PageUnite, DBConnector as UniteDBConnector 
    REAL_PAGES_AVAILABLE = True
    print("✓ PageUnite chargée avec succès")
    
    # Alias pour l'utilisation dans PageInfoArticle (contexte Article/Stock)
    PageStock = PageUnite
    StockDBConnector = UniteDBConnector
    # NOTE: PageMouvement utilisera l'implémentation RealPageMouvement intégrée
    # si le fichier original n'est pas trouvé.
    PageMouvement = RealPageMouvement
    MouvementDBConnector = None # Le connecteur est géré en interne
    PrixDBConnector = None
    FournisseurDBConnector = None
    
    
except ImportError as e:
    print(f"ATTENTION: Utilisation de classes de substitution. Erreur lors de l'import de page_unite: {e}")
    REAL_PAGES_AVAILABLE = False
    
    # Connecteurs de BDD fictifs ou None
    UniteDBConnector = None
    StockDBConnector = None
    MouvementDBConnector = None 
    FournisseurDBConnector = None
    PrixDBConnector = None
    
    # Définir les classes de substitution (Concepts Article/Stock)
    class PageStock(ctk.CTkFrame): 
        """
        Classe de substitution pour la page Inventaire/Stock (PageUnite).
        """
        def __init__(self, master, db_connector, initial_idarticle=None):
            super().__init__(master, fg_color="white")
            info_frame = ctk.CTkFrame(self, fg_color="#e8f4f8", corner_radius=10)
            info_frame.pack(pady=50, padx=20, fill="both", expand=True)
            
            ctk.CTkLabel(
                info_frame, 
                text="📦 Gestion du Stock / Unité (SUBSTITUTION)",
                font=("Arial", 20, "bold"),
                text_color="#2c3e50"
            ).pack(pady=20)
            
            ctk.CTkLabel(
                info_frame,
                text="Le fichier 'page_unite.py' ou la classe 'PageUnite' n'a pas pu être importé.\n\n"
                     "Cette page permettrait de gérer les niveaux de stock, les unités et l'inventaire.\n\n"
                     f"ID Article sélectionné: {initial_idarticle or 'Non spécifié'}",
                font=("Arial", 12),
                text_color="#555",
                justify="center"
            ).pack(pady=10)
            
            # Exemple de tableau
            tree_frame = ctk.CTkFrame(info_frame, fg_color="white")
            tree_frame.pack(pady=20, padx=20, fill="both", expand=True)
            
            columns = ("Localisation", "Quantité", "Dernière MAJ")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=10)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=150)
            
            tree.pack(fill="both", expand=True)
            
            # Données d'exemple
            tree.insert("", "end", values=("Entrepôt A", "150", "20/11/2025"))
            tree.insert("", "end", values=("Magasin Principal", "45", "20/11/2025"))
    
    # --- Les autres classes de substitution restent les mêmes ---
    
    class PageUnite(ctk.CTkFrame):
        def __init__(self, master, db_connector, initial_idarticle=None):
            super().__init__(master, fg_color="white")
            info_frame = ctk.CTkFrame(self, fg_color="#fff3cd", corner_radius=10)
            info_frame.pack(pady=50, padx=20, fill="both", expand=True)
            ctk.CTkLabel(info_frame, text="🚚 Mise à jour unité", font=("Arial", 20, "bold"), text_color="#856404").pack(pady=20)
            ctk.CTkLabel(info_frame, text=f"ID Article sélectionné: {initial_idarticle or 'Non spécifié'}", font=("Arial", 12), text_color="#555", justify="center").pack(pady=10)
    
    class PageFournisseur(ctk.CTkFrame):
        def __init__(self, master, db_connector, initial_idarticle=None):
            super().__init__(master, fg_color="white")
            info_frame = ctk.CTkFrame(self, fg_color="#fff3cd", corner_radius=10)
            info_frame.pack(pady=50, padx=20, fill="both", expand=True)
            ctk.CTkLabel(info_frame, text="🚚 Gestion des Fournisseurs", font=("Arial", 20, "bold"), text_color="#856404").pack(pady=20)
            ctk.CTkLabel(info_frame, text=f"ID Article sélectionné: {initial_idarticle or 'Non spécifié'}", font=("Arial", 12), text_color="#555", justify="center").pack(pady=10)
    
    # IMPORTANT: Remplacer la classe de substitution vide par l'implémentation de RealPageMouvement
    # C'est la solution la plus simple pour garantir son utilisation.
    PageMouvement = RealPageMouvement # Utilise la classe intégrée
    print("✓ RealPageMouvement utilisée comme PageMouvement (Historique Mouvement)")

    class PagePrix(ctk.CTkFrame):
        def __init__(self, master, db_connector, initial_idarticle=None):
            super().__init__(master, fg_color="white")
            info_frame = ctk.CTkFrame(self, fg_color="#fff3cd", corner_radius=10)
            info_frame.pack(pady=50, padx=20, fill="both", expand=True)
            ctk.CTkLabel(info_frame, text="🚚 Mise à jour prix", font=("Arial", 20, "bold"), text_color="#856404").pack(pady=20)
            ctk.CTkLabel(info_frame, text=f"ID Article sélectionné: {initial_idarticle or 'Non spécifié'}", font=("Arial", 12), text_color="#555", justify="center").pack(pady=10)
        
            
    def _show_fallback_message(self):
        """Afficher un message si PagePrixListe n'est pas disponible"""
        info_frame = ctk.CTkFrame(self, fg_color="#d1ecf1", corner_radius=10)
        info_frame.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.8, relheight=0.6)
        
        ctk.CTkLabel(
            info_frame, 
            text="💰 Historique des Prix (SUBSTITUTION)",
            font=("Arial", 20, "bold"),
            text_color="#0c5460"
        ).pack(pady=20)
        
        ctk.CTkLabel(
            info_frame,
            text="Le fichier 'page_prixListe.py' n'a pas pu être importé.\n\n"
                 "Cette page permettrait de consulter l'historique des prix de l'article.\n\n"
                 f"ID Article sélectionné: {self.initial_idarticle or 'Non spécifié'}",
            font=("Arial", 12),
            text_color="#555",
            justify="center"
        ).pack(pady=10)
        
        # Exemple de tableau
        tree_frame = ctk.CTkFrame(info_frame, fg_color="white")
        tree_frame.pack(pady=20, padx=20, fill="both", expand=True)
        
        columns = ("Date", "Prix", "Utilisateur")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=10)
        
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=150)
        
        tree.pack(fill="both", expand=True)
        
        # Données d'exemple
        tree.insert("", "end", values=("10/12/2025", "1 250,00 Ar", "Admin"))
        tree.insert("", "end", values=("01/12/2025", "1 200,00 Ar", "Admin"))

# --- FIN DES CLASSES DE SUBSTITUTION / AJUSTEMENTS D'IMPORT ---


class PageInfoArticle(ctk.CTkFrame):
    def __init__(self, master, db_conn=None, session_data=None, initial_idarticle=None):
        """
        Page d'information détaillée d'un article.
        """
        super().__init__(master)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        self.db_conn = db_conn
        self.session_data = session_data
        
        # S'assurer que initial_idarticle est une chaîne, ou None
        self.initial_idarticle = str(initial_idarticle) if initial_idarticle is not None else None
        
        # Créer les DBConnectors spécifiques (logique simplifiée)
        self.db_connectors = {
            'stock': StockDBConnector, 
            'unite': UniteDBConnector,
            'mouvement': MouvementDBConnector, # AJOUTÉ
            'fournisseur': FournisseurDBConnector, 
            'prix': PrixDBConnector,
        }
        
        self.views = {} 
        self.current_view_name = None 
        
        self.create_sidebar()
        self.create_main_container()
        
        # Initialisation et masquage des vues
        self._initialize_views()
        self.show_view(None) 

    def create_sidebar(self):
        self.sidebar_frame = ctk.CTkFrame(self, width=200, corner_radius=0, fg_color="#3b8ed4")
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(
            self.sidebar_frame, 
            text="Article Détaillé", 
            font=ctk.CTkFont(size=16, weight="bold"), 
            text_color="white"
        ).grid(row=0, column=0, padx=20, pady=(20, 10))

        # Les clés du dictionnaire sont les noms affichés
        self.update_vars = {
            "Unite": tk.StringVar(value="Off"),
            "Stock": tk.StringVar(value="Off"),
            "Fournisseur": tk.StringVar(value="Off"),
            "Prix": tk.StringVar(value="Off"),
            "Mouvement": tk.StringVar(value="Off")
        }
        
        checkbox_config = {
            "fg_color": "#2980b9",
            "hover_color": "#3498db",
            "checkmark_color": "white",
            "text_color": "white",
            "font": ctk.CTkFont(size=13),
            "corner_radius": 5
        }
        
        # Checkbox Stock (utilise PageStock/PageUnite)
        self.checkbox_stock = ctk.CTkCheckBox(
            self.sidebar_frame, 
            text="Mise à jour Unité", 
            command=lambda: self.on_checkbox_click("Stock", "PageStock"),
            variable=self.update_vars["Stock"], 
            onvalue="On", 
            offvalue="Off",
            **checkbox_config
        )
        self.checkbox_stock.grid(row=1, column=0, padx=15, pady=(15, 5), sticky="w")
        
        # Checkbox Mouvement
        # ATTENTION: Le nom de la classe est PageMouvement, mais la clé de la vue est "PageMouvement"
        self.checkbox_mouvement = ctk.CTkCheckBox(
            self.sidebar_frame, 
            text="Historique Mouvement", 
            command=lambda: self.on_checkbox_click("Mouvement", "PageMouvement"),
            variable=self.update_vars["Mouvement"], 
            onvalue="On", 
            offvalue="Off",
            **checkbox_config
        )
        self.checkbox_mouvement.grid(row=2, column=0, padx=15, pady=5, sticky="w")

        # Checkbox Prix
        self.checkbox_prix = ctk.CTkCheckBox(
            self.sidebar_frame, 
            text="Historique Prix", 
            command=lambda: self.on_checkbox_click("Prix", "PagePrixListe"),
            variable=self.update_vars["Prix"], 
            onvalue="On", 
            offvalue="Off",
            **checkbox_config
        )
        self.checkbox_prix.grid(row=3, column=0, padx=15, pady=5, sticky="w")

        # Checkbox Fournisseur
        self.checkbox_fournisseur = ctk.CTkCheckBox(
            self.sidebar_frame, 
            text="Fournisseurs", 
            command=lambda: self.on_checkbox_click("Fournisseur", "PageArticleFrs"),  # ✓ CORRIGÉ
            variable=self.update_vars["Fournisseur"], 
            onvalue="On", 
            offvalue="Off",
            **checkbox_config
        )
        self.checkbox_fournisseur.grid(row=4, column=0, padx=15, pady=(5, 20), sticky="w")

    def create_main_container(self):
        self.right_panel = ctk.CTkFrame(self, fg_color="transparent")
        self.right_panel.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        self.right_panel.grid_columnconfigure(0, weight=1)
        self.right_panel.grid_rowconfigure(1, weight=1)

        # En-tête bleu
        self.title_frame = ctk.CTkFrame(self.right_panel, corner_radius=8, fg_color="#3b8ed4", height=60)
        self.title_frame.grid(row=0, column=0, sticky="ew", padx=5, pady=(5, 10))
        self.title_frame.grid_propagate(False)
    
        # Titre (OK d'utiliser pack ICI car title_frame n'a pas de grid interne)
        title_text = f"Détail de l'Article" + (f" - ID: {self.initial_idarticle}" if self.initial_idarticle else "")
        ctk.CTkLabel(self.title_frame, text=title_text, font=ctk.CTkFont(size=18, weight="bold"), text_color="white").pack(expand=True)
    
        # Conteneur des vues (C'est ici que l'erreur se produit souvent)
        self.view_container = ctk.CTkFrame(self.right_panel, fg_color="white")
        self.view_container.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        self.view_container.grid_rowconfigure(0, weight=1)
        self.view_container.grid_columnconfigure(0, weight=1)
    
        # Message d'accueil - utilisez GRID au lieu de PACK
        self.welcome_frame = ctk.CTkFrame(self.view_container, fg_color="white")
        self.welcome_frame.grid(row=0, column=0, sticky="nsew") # CHANGÉ : pack() -> grid()
        
    def _initialize_views(self):
        """Instancie toutes les vues une seule fois en passant l'ID Article initial."""

        # Page Stock/Unite
        self.views["PageStock"] = PageStock(
            self.view_container,
            db_connector=self.db_connectors['stock'],
            initial_idarticle=self.initial_idarticle
        )
        print("✓ PageStock (Unite) chargée avec succès")

        # Page Mouvement
        self.views["PageMouvement"] = PageMouvement(
            self.view_container,
            db_connector=self.db_connectors['mouvement'],
            initial_idarticle=self.initial_idarticle
        )
        print("✓ PageMouvement chargée avec succès")

        # Page Prix
        try:
            self.views["PagePrixListe"] = PagePrixListe(
                self.view_container,
                db_connector=self.db_connectors['prix'],
                initial_idarticle=self.initial_idarticle
            )
            print("✓ PagePrixListe chargée avec succès")
        except Exception as e:
            print(f"⚠ Erreur lors du chargement de PagePrixListe: {e}")
            self.views["PagePrixListe"] = PagePrix(
                self.view_container,
                db_connector=self.db_connectors['prix'],
                initial_idarticle=self.initial_idarticle
            )
        
        # Page Fournisseur - PageArticleFrs n'accepte que master et initial_idarticle
        self.views["PageArticleFrs"] = PageArticleFrs(
            self.view_container,                  # master uniquement
            initial_idarticle=self.initial_idarticle  # seul autre paramètre accepté
        )
        print("✓ PageArticleFrs chargée avec succès")

        

    def show_view(self, view_name):
        """Montre la vue spécifiée et masque les autres."""
        # Masquer le message d'accueil
        if hasattr(self, 'welcome_frame'):
            self.welcome_frame.grid_forget() # Utilisez grid_forget
    
        # Masquer toutes les vues existantes
        for frame in self.views.values():
            frame.grid_forget() # Assurez-vous d'utiliser grid_forget partout
        
        # Afficher la vue demandée
        if view_name and view_name in self.views:
            frame_to_show = self.views[view_name]
            # FORCEZ L'UTILISATION DE GRID ICI
            frame_to_show.grid(row=0, column=0, sticky="nsew") 
            self.current_view_name = view_name
        else:
            if hasattr(self, 'welcome_frame'):
                self.welcome_frame.grid(row=0, column=0, sticky="nsew")
            self.current_view_name = None

    def on_checkbox_click(self, checkbox_key, view_class_name):
        """Gère le clic sur les checkboxes pour basculer les vues."""
        
        current_state = self.update_vars[checkbox_key].get()
        
        # Décocher tous les autres, peu importe l'état actuel
        for key, var in self.update_vars.items():
            if key != checkbox_key:
                var.set("Off")
        
        if current_state == "On":
            # Si le clic a mis l'état sur "On", afficher la vue
            print(f"Tentative d'affichage de la vue: {view_class_name}")
            self.show_view(view_class_name)
        else:
            # Si le clic a mis l'état sur "Off", masquer toutes les vues
            self.show_view(None)


# Test de la page
if __name__ == "__main__":
    ctk.set_appearance_mode("light") 
    ctk.set_default_color_theme("blue")
    
    app = ctk.CTk()
    app.title("Test PageInfoArticle")
    app.geometry("1200x700")
    
    app.grid_columnconfigure(0, weight=1)
    app.grid_rowconfigure(0, weight=1)

    # Initialisation avec un ID Article fictif
    page_frame = PageInfoArticle(master=app, db_conn=None, initial_idarticle="1009")
    page_frame.grid(row=0, column=0, sticky="nsew")

    app.mainloop()