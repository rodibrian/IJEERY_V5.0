import customtkinter as ctk
from tkinter import ttk, messagebox
import psycopg2
import json
from datetime import datetime, timedelta

# Importations des classes externes
from pages.page_peremption import PageGestionPeremption
from pages.page_inventaire import PageInventaire

class PageStock(ctk.CTkFrame):
    def __init__(self, master, db_conn=None, session_data=None, iduser=None):
        super().__init__(master)
        self.clignotement_actif = False
        self.couleur_alerte = "#d32f2f"
        
        # Gestion robuste de l'ID utilisateur pour la traçabilité
        if iduser is not None:
            self.iduser = iduser
        elif session_data and 'user_id' in session_data:
            self.iduser = session_data['user_id']
        else:
            self.iduser = 1  
            
        self.magasins = []
        self.colonnes_dynamiques = []
        
        self.setup_ui()
        self.charger_magasins()
        self.charger_stocks()
    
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
        except Exception as err:
            messagebox.showerror("Erreur de connexion", f"Erreur : {err}")
            return None

    def formater_nombre(self, nombre):
        """Formate les nombres pour l'affichage (ex: 1.250,00)"""
        try:
            return f"{float(nombre):,.2f}".replace(',', ' ').replace('.', ',').replace(' ', '.')
        except:
            return "0,00"

    def setup_ui(self):
        # ... (Partie Recherche et Boutons identique à votre fichier)
        titre = ctk.CTkLabel(self, text="📦 Gestion des Stocks", font=ctk.CTkFont(size=20, weight="bold"))
        titre.pack(pady=10)
        
        frame_recherche = ctk.CTkFrame(self)
        frame_recherche.pack(fill="x", padx=20, pady=10)
        
        self.entry_recherche = ctk.CTkEntry(frame_recherche, placeholder_text="Code, désignation...", width=300)
        self.entry_recherche.pack(side="left", padx=5)
        self.entry_recherche.bind('<KeyRelease>', self.rechercher_stock)
        
        ctk.CTkButton(frame_recherche, text="🔄 Actualiser", command=self.charger_stocks, fg_color="#2e7d32").pack(side="left", padx=10)
        
        self.btn_peremption = ctk.CTkButton(frame_recherche, text="🛡️ Articles Périmés", command=self.ouvrir_fenetre_peremption, fg_color="#d32f2f")
        self.btn_peremption.pack(side="right", padx=10)

        self.btn_export = ctk.CTkButton(frame_recherche, text="Export Excel", command=self.exporter_stocks, fg_color="#0288d1")
        self.btn_export.pack(side="right", padx=10)
        
        # Zone du Treeview
        self.tree_frame_inner = ctk.CTkFrame(self)
        self.tree_frame_inner.pack(fill="both", expand=True, padx=20, pady=10)
        self.tree = None 

        # Barre d'état (Correction des noms ici)
        frame_info = ctk.CTkFrame(self)
        frame_info.pack(fill="x", padx=20, pady=10)
        
        self.label_total_articles = ctk.CTkLabel(frame_info, text="Total articles: 0", font=ctk.CTkFont(size=12, weight="bold"))
        self.label_total_articles.pack(side="left", padx=20)
        
        # ✅ NOM CORRIGÉ (SANS ACCENT)
        self.label_derniere_maj = ctk.CTkLabel(frame_info, text="Dernière mise à jour: --", font=ctk.CTkFont(size=12))
        self.label_derniere_maj.pack(side="right", padx=20)

    def creer_treeview(self):
        """Initialise le tableau dynamiquement avec gestion du double-clic"""
        if self.tree:
            self.tree.destroy()
        
        colonnes_fixes = ("Code", "Désignation", "Unité", "Prix")
        colonnes_magasins = [mag[1] for mag in self.magasins]
        self.colonnes_dynamiques = colonnes_fixes + tuple(colonnes_magasins) + ("Total",)
        
        self.tree = ttk.Treeview(self.tree_frame_inner, columns=self.colonnes_dynamiques, show="headings")
        
        # ✅ LIAISON CORRECTE DU DOUBLE-CLIC
        self.tree.bind("<Double-1>", self.ouvrir_inventaire_double_clic)
        
        for col in self.colonnes_dynamiques:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=110, anchor='center')

        self.tree.pack(side="left", fill="both", expand=True)
        sb = ctk.CTkScrollbar(self.tree_frame_inner, orientation="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")

    def charger_stocks(self):
        """Remplit le tableau et synchronise les données avec le dernier prix enregistré"""
        # 1. Calculer et mettre à jour la table physique tb_stock d'abord
        self.mettre_a_jour_tb_stock()
    
        # 2. Recréer le treeview vide
        self.creer_treeview()
    
        conn = self.connect_db()
        if not conn: return
    
        try:
            cursor = conn.cursor()
            # Utilisation de DISTINCT ON pour récupérer uniquement le prix le plus récent par article/unité
            query = """
                SELECT DISTINCT ON (u.codearticle)
                    a.idarticle, 
                    u.codearticle, 
                    a.designation, 
                    u.designationunite, 
                    u.idunite, 
                    COALESCE(p.prix, 0) as dernier_prix
                FROM tb_article a
                INNER JOIN tb_unite u ON a.idarticle = u.idarticle
                LEFT JOIN tb_prix p ON (a.idarticle = p.idarticle AND u.idunite = p.idunite)
                WHERE a.deleted = 0
                ORDER BY u.codearticle, p.dateregistre DESC
            """
            cursor.execute(query)
            articles = cursor.fetchall()
        
            for art in articles:
                stocks_mag = []
                total = 0
                for mag in self.magasins:
                    # Utilise la valeur mise à jour
                    s = self.calculer_stock_article(art[0], art[4], mag[0])
                    stocks_mag.append(self.formater_nombre(s))
                    total += s
            
                # art[5] contient maintenant le prix avec la dateregistre la plus récente
                vals = [art[1], art[2], art[3], self.formater_nombre(art[5])] + stocks_mag + [self.formater_nombre(total)]
                self.tree.insert("", "end", values=vals)
            
            # Mise à jour du compteur total d'articles
            self.label_total_articles.configure(text=f"Total articles: {len(articles)}")
            self.label_derniere_maj.configure(text=f"MàJ: {datetime.now().strftime('%H:%M:%S')}")
        except Exception as e:
            print(f"Erreur chargement stocks: {e}")
            messagebox.showerror("Erreur", f"Erreur lors du chargement : {e}")
        finally:
            conn.close()
    
    def calculer_stock_article(self, idarticle, idunite, idmag=None):
        """
        Calcule le stock d'un article pour un magasin donné
        Prend en compte les conversions d'unités hiérarchiques ET les ajustements d'inventaire
        """
        conn = self.connect_db()
        if not conn:
            return 0

        try:
            cursor = conn.cursor()
    
            # Récupérer toutes les unités de cet article avec leur qtunite
            cursor.execute("""
            SELECT idunite, COALESCE(qtunite, 1) as qtunite
            FROM tb_unite 
            WHERE idarticle = %s
            ORDER BY idunite ASC 
        """, (idarticle,))
            unites_article = cursor.fetchall()
    
            if not unites_article:
                return 0
    
            # L'unité de base est la première dans la liste triée
            idunite_base = unites_article[0][0]
    
            # Créer un dictionnaire : {idunite: facteur_vers_base}
            facteurs_conversion = {}
    
            # L'unité de base a un facteur de 1
            facteurs_conversion[idunite_base] = 1.0
    
            # Pour les autres unités, calculer le facteur cumulatif
            facteur_cumul = 1.0
            for i, (id_unite, qt_unite) in enumerate(unites_article):
                if i == 0:
                    facteurs_conversion[id_unite] = 1.0
                else:
                    facteur_cumul *= qt_unite
                    facteurs_conversion[id_unite] = facteur_cumul
    
            # Construire la clause WHERE pour le magasin
            clause_mag = "AND idmag = %s" if idmag else ""
            params_mag = [idmag] if idmag else []
    
            # Calculer le stock total dans l'unité de base
            stock_en_unite_base = 0
    
            # Pour chaque unité de l'article, calculer le stock et le convertir vers l'unité de base
            for idunite_source, qtunite_source in unites_article:
                # 1. Livraisons fournisseurs (ENTRÉE)
                query_livraison = f"""
                SELECT COALESCE(SUM(qtlivrefrs), 0) 
                FROM tb_livraisonfrs 
                WHERE idarticle = %s AND idunite = %s {clause_mag}
            """
                cursor.execute(query_livraison, [idarticle, idunite_source] + params_mag)
                total_livraison = cursor.fetchone()[0] or 0
        
                # 2. Ventes (SORTIE)
                query_vente = f"""
                SELECT COALESCE(SUM(qtvente), 0) 
                FROM tb_ventedetail 
                WHERE idarticle = %s AND idunite = %s {clause_mag}
            """
                cursor.execute(query_vente, [idarticle, idunite_source] + params_mag)
                total_vente = cursor.fetchone()[0] or 0
        
                # 3. Sorties (SORTIE)
                query_sortie = f"""
                SELECT COALESCE(SUM(qtsortie), 0) 
                FROM tb_sortiedetail 
                WHERE idarticle = %s AND idunite = %s {clause_mag}
            """
                cursor.execute(query_sortie, [idarticle, idunite_source] + params_mag)
                total_sortie = cursor.fetchone()[0] or 0
        
                # 4. Transferts sortants (SORTIE)
                query_transfert_sortie = """
                SELECT COALESCE(SUM(td.qttransfertsortie), 0)
                FROM tb_transfertdetail td
                INNER JOIN tb_transfert t ON td.idtransfert = t.idtransfert
                WHERE td.idarticle = %s AND td.idunite = %s
            """
                params_transfert_sortie = [idarticle, idunite_source]
                if idmag:
                    query_transfert_sortie += " AND t.idmagsortie = %s"
                    params_transfert_sortie.append(idmag)
        
                cursor.execute(query_transfert_sortie, params_transfert_sortie)
                total_transfert_sortie = cursor.fetchone()[0] or 0
        
                # 5. Transferts entrants (ENTRÉE)
                query_transfert_entree = """
                SELECT COALESCE(SUM(td.qttransfertentree), 0)
                FROM tb_transfertdetail td
                INNER JOIN tb_transfert t ON td.idtransfert = t.idtransfert
                WHERE td.idarticle = %s AND td.idunite = %s
            """
                params_transfert_entree = [idarticle, idunite_source]
                if idmag:
                    query_transfert_entree += " AND t.idmagentree = %s"
                    params_transfert_entree.append(idmag)
        
                cursor.execute(query_transfert_entree, params_transfert_entree)
                total_transfert_entree = cursor.fetchone()[0] or 0
            
                # 6. AVOIR (ENTRÉE)
                query_avoir = f"""
                SELECT COALESCE(SUM(qtavoir), 0) 
                FROM tb_avoirdetail 
                WHERE idarticle = %s AND idunite = %s {clause_mag}
            """
                cursor.execute(query_avoir, [idarticle, idunite_source] + params_mag)
                total_avoir = cursor.fetchone()[0] or 0
        
                # Calcul du stock pour cette unité source
                stock_unite_source = (total_livraison + total_avoir + total_transfert_entree - 
                             total_vente - total_sortie - total_transfert_sortie)
        
                # Convertir vers l'unité de base
                facteur_vers_base = facteurs_conversion.get(idunite_source, 1.0)
                stock_en_unite_base += stock_unite_source * facteur_vers_base
    
            # ✅ CORRECTION MAJEURE : Récupérer le codearticle pour chercher les inventaires
            cursor.execute("""
            SELECT codearticle FROM tb_unite WHERE idarticle = %s AND idunite = %s
        """, (idarticle, idunite))
            res_code = cursor.fetchone()
        
            if res_code and idmag:
                code_article = res_code[0]
            
                # 7. AJUSTEMENTS D'INVENTAIRE
                # Récupérer le dernier inventaire validé pour cet article et ce magasin
                cursor.execute("""
                SELECT qtinventaire, date 
                FROM tb_inventaire 
                WHERE codearticle = %s AND idmag = %s
                ORDER BY date DESC
                LIMIT 1
            """, (code_article, idmag))
            
                dernier_inventaire = cursor.fetchone()
            
                if dernier_inventaire:
                    qt_inventaire = dernier_inventaire[0]
                    date_inventaire = dernier_inventaire[1]
                
                    # Convertir l'unité de base vers l'unité cible
                    facteur_cible = facteurs_conversion.get(idunite, 1.0)
                    if facteur_cible == 0:
                        return 0
                    
                    stock_calcule_avant_inv = stock_en_unite_base / facteur_cible
                
                    # Calculer les mouvements APRÈS l'inventaire
                    mouvements_apres = 0
                
                    for idunite_source, qtunite_source in unites_article:
                        # Livraisons après inventaire
                        cursor.execute(f"""
                        SELECT COALESCE(SUM(qtlivrefrs), 0) 
                        FROM tb_livraisonfrs 
                        WHERE idarticle = %s AND idunite = %s AND idmag = %s
                        AND dateregistre > %s
                    """, (idarticle, idunite_source, idmag, date_inventaire))
                        liv_apres = cursor.fetchone()[0] or 0
                    
                        # Ventes après inventaire
                        cursor.execute(f"""
                        SELECT COALESCE(SUM(vd.qtvente), 0) 
                        FROM tb_ventedetail vd
                        INNER JOIN tb_vente v ON vd.idvente = v.id
                        WHERE vd.idarticle = %s AND vd.idunite = %s AND vd.idmag = %s
                        AND v.dateregistre > %s
                    """, (idarticle, idunite_source, idmag, date_inventaire))
                        vte_apres = cursor.fetchone()[0] or 0
                    
                        # Sorties après inventaire
                        cursor.execute(f"""
                        SELECT COALESCE(SUM(sd.qtsortie), 0) 
                        FROM tb_sortiedetail sd
                        INNER JOIN tb_sortie s ON sd.idsortie = s.id
                        WHERE sd.idarticle = %s AND sd.idunite = %s AND sd.idmag = %s
                        AND s.dateregistre > %s
                    """, (idarticle, idunite_source, idmag, date_inventaire))
                        sort_apres = cursor.fetchone()[0] or 0
                    
                        # Avoir après inventaire
                        cursor.execute(f"""
                        SELECT COALESCE(SUM(ad.qtavoir), 0) 
                        FROM tb_avoirdetail ad
                        INNER JOIN tb_avoir a ON ad.idavoir = a.id
                        WHERE ad.idarticle = %s AND ad.idunite = %s AND ad.idmag = %s
                        AND a.dateregistre > %s
                    """, (idarticle, idunite_source, idmag, date_inventaire))
                        avoir_apres = cursor.fetchone()[0] or 0
                    
                        # Transferts sortants après inventaire
                        cursor.execute("""
                        SELECT COALESCE(SUM(td.qttransfertsortie), 0)
                        FROM tb_transfertdetail td
                        INNER JOIN tb_transfert t ON td.idtransfert = t.idtransfert
                        WHERE td.idarticle = %s AND td.idunite = %s
                        AND t.idmagsortie = %s AND t.dateregistre > %s
                    """, (idarticle, idunite_source, idmag, date_inventaire))
                        transf_sort_apres = cursor.fetchone()[0] or 0
                    
                        # Transferts entrants après inventaire
                        cursor.execute("""
                        SELECT COALESCE(SUM(td.qttransfertentree), 0)
                        FROM tb_transfertdetail td
                        INNER JOIN tb_transfert t ON td.idtransfert = t.idtransfert
                        WHERE td.idarticle = %s AND td.idunite = %s
                        AND t.idmagentree = %s AND t.dateregistre > %s
                    """, (idarticle, idunite_source, idmag, date_inventaire))
                        transf_entr_apres = cursor.fetchone()[0] or 0
                    
                        # Calculer mouvement dans cette unité et convertir
                        mouv_unite = (liv_apres + avoir_apres + transf_entr_apres - 
                                 vte_apres - sort_apres - transf_sort_apres)
                    
                        facteur_vers_base = facteurs_conversion.get(idunite_source, 1.0)
                        mouvements_apres += mouv_unite * facteur_vers_base
                
                    # Stock final = Inventaire + Mouvements après inventaire (converti)
                    mouvements_apres_converti = mouvements_apres / facteur_cible
                    stock_final = qt_inventaire + mouvements_apres_converti
                
                    return stock_final
    
            # Convertir de l'unité de base vers l'unité cible demandée
            facteur_cible = facteurs_conversion.get(idunite, 1.0)
    
            if facteur_cible == 0:
                return 0
    
            stock_final = stock_en_unite_base / facteur_cible
            return stock_final
    
        except Exception as e:
            print(f"Erreur calcul stock: {str(e)}")
            import traceback
            traceback.print_exc()
            return 0
        finally:
            cursor.close()
            conn.close()
            
    def charger_magasins(self):
        """Charge la liste des magasins (Méthode manquante rétablie)"""
        conn = self.connect_db()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT idmag, designationmag FROM tb_magasin WHERE deleted = 0 ORDER BY designationmag")
                self.magasins = cursor.fetchall()
            except Exception as e:
                print(f"Erreur magasins: {e}")
            finally:
                conn.close()

    def ouvrir_inventaire_double_clic(self, event):
        """Récupère l'article et ouvre la fenêtre d'inventaire"""
        selection = self.tree.selection()
        if not selection: return
        
        values = self.tree.item(selection[0], "values")
        code_art = values[0]

        conn = self.connect_db()
        if conn:
            cursor = conn.cursor()
            cursor.execute("SELECT idarticle FROM tb_unite WHERE codearticle = %s", (code_art,))
            res = cursor.fetchone()
            conn.close()
            
            if res:
                article_info = {"idarticle": res[0], "designation": values[1], "code": code_art}
                # On passe l'ID utilisateur pour le log de traçabilité
                PageInventaire(self, article_info, self.iduser)
    
    def rechercher_stock(self, event=None):
        """Filtre les stocks selon la recherche"""
        terme_recherche = self.entry_recherche.get().lower()
        
        if not terme_recherche:
            # Réafficher tout si la recherche est vide
            for item in self.tree.get_children():
                self.tree.reattach(item, '', 'end')
            return
        
        # Parcourir tous les items
        for item in self.tree.get_children():
            values = self.tree.item(item)['values']
            
            # Chercher dans code et désignation
            code = str(values[0]).lower()
            designation = str(values[1]).lower()
            
            if terme_recherche in code or terme_recherche in designation:
                self.tree.reattach(item, '', 'end')
            else:
                self.tree.detach(item)
    
    def exporter_stocks(self):
        """Exporte les stocks vers un fichier CSV"""
        try:
            from tkinter import filedialog
            import csv
            
            # Demander où enregistrer
            fichier = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
                initialfile=f"stocks_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            )
            
            if not fichier:
                return
            
            # Écrire le CSV
            with open(fichier, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f, delimiter=';')
                
                # En-têtes
                writer.writerow(self.colonnes_dynamiques)
                
                # Données
                for item in self.tree.get_children():
                    values = self.tree.item(item)['values']
                    writer.writerow(values)
            
            messagebox.showinfo("Succès", f"Stocks exportés vers:\n{fichier}")
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de l'export: {str(e)}")
    
    def mettre_a_jour_tb_stock(self):
        """
        Synchronise les calculs dynamiques avec la table physique tb_stock 
        en utilisant codearticle comme identifiant.
        """
        conn = self.connect_db()
        if not conn:
            return
    
        try:
            cursor = conn.cursor()
        
            # 1. Récupérer tous les articles avec leur code et leur unité de référence
            # On récupère codearticle pour la liaison tb_stock
            cursor.execute("""
                SELECT DISTINCT a.idarticle, u.idunite, u.codearticle
                FROM tb_article a
                INNER JOIN tb_unite u ON a.idarticle = u.idarticle
                WHERE a.deleted = 0
            """)
            articles = cursor.fetchall()
        
            compteur_maj = 0
            compteur_ins = 0
        
            # 2. Pour chaque article et chaque magasin, calculer et synchroniser
            for idarticle, idunite, code_art in articles:
                for idmag, _ in self.magasins:
                    # Calcul complexe basé sur les mouvements (livraisons, ventes, etc.)
                    stock_calcule = self.calculer_stock_article(idarticle, idunite, idmag)
                
                    # Vérifier si l'enregistrement existe pour ce codearticle dans ce magasin
                    cursor.execute("""
                        SELECT 1 FROM tb_stock 
                        WHERE codearticle = %s AND idmag = %s
                    """, (code_art, idmag))
                
                    existe = cursor.fetchone()
                
                    if existe:
                        # UPDATE : Mise à jour du stock physique
                        cursor.execute("""
                            UPDATE tb_stock 
                            SET qtstock = %s
                            WHERE codearticle = %s AND idmag = %s
                        """, (stock_calcule, code_art, idmag))
                        compteur_maj += 1
                    else:
                        # INSERT : Création de la ligne si elle n'existe pas
                        cursor.execute("""
                            INSERT INTO tb_stock (codearticle, idmag, qtstock, qtalert, deleted)
                            VALUES (%s, %s, %s, 0, 0)
                        """, (code_art, idmag, stock_calcule))
                        compteur_ins += 1
        
            conn.commit()
            print(f"Synchronisation terminée : {compteur_maj} mises à jour, {compteur_ins} créations.")
        
        except Exception as e:
            conn.rollback()
            messagebox.showerror("Erreur de synchronisation", f"Détails : {str(e)}")
        finally:
            cursor.close()
            conn.close()

    def ouvrir_fenetre_peremption(self):
        """Ouvre une fenêtre Toplevel affichant les articles périmés"""
        # Création de la fenêtre surgissante
        self.fenetre_peremp = ctk.CTkToplevel(self)
        self.fenetre_peremp.title("Suivi des Péremptions")
        self.fenetre_peremp.geometry("1100x700")
        
        # S'assurer que la fenêtre est au-dessus
        self.fenetre_peremp.attributes('-topmost', True)
        self.fenetre_peremp.focus_set()
        
        # Instance de la page de péremption
        # On passe self.iduser pour maintenir la session
        self.page_peremp = PageGestionPeremption(self.fenetre_peremp, iduser=self.iduser)
        self.page_peremp.pack(fill="both", expand=True, padx=10, pady=10)

    def mettre_a_jour_badge_peremption(self):
        """Analyse les dates et ajuste la couleur et le texte du bouton"""
        conn = self.connect_db()
        if not conn: return

        try:
            cursor = conn.cursor()
            query = "SELECT l.idarticle, l.idunite, l.dateperemption FROM tb_livraisonfrs l WHERE l.dateperemption IS NOT NULL"
            cursor.execute(query)
            lignes = cursor.fetchall()
        
            aujourdhui = datetime.now().date()
            un_mois = aujourdhui + timedelta(days=30) #
        
            nb_perimes = 0
            nb_urgents = 0

            for id_art, id_uni, d_peremp in lignes:
                stock = self.calculer_stock_article(id_art, id_uni)
                if stock > 0:
                    if d_peremp <= aujourdhui:
                        nb_perimes += 1
                    elif d_peremp <= un_mois:
                        nb_urgents += 1

            total_alertes = nb_perimes + nb_urgents
        
            if nb_perimes > 0:
                # État Critique : Rouge clignotant
                self.btn_peremption.configure(text=f"🚨 PÉRIMÉS ({nb_perimes})")
                self.couleur_alerte = "#d32f2f"
                if not self.clignotement_actif:
                    self.clignoter_bouton()
            elif nb_urgents > 0:
                # État Alerte : Orange fixe
                self.clignotement_actif = False
                self.btn_peremption.configure(text=f"⚠️ Alerte ({nb_urgents})", fg_color="#fb8c00", hover_color="#ef6c00")
            else:
                # État Normal : Gris ou Bleu standard
                self.clignotement_actif = False
                self.btn_peremption.configure(text="🛡️ Articles Périmés", fg_color="#2c3e50")

        except Exception as e:
            print(f"Erreur badge: {e}")
        finally:
            cursor.close()
            conn.close()

        
if __name__ == "__main__":
    app = ctk.CTk()
    app.geometry("850x700")
    
    iduser = 1
    
    page = PageStock(app, iduser)
    page.pack(fill="both", expand=True)
    
    app.mainloop()