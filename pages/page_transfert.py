import customtkinter as ctk
from tkinter import ttk, messagebox
import psycopg2
import json
from datetime import datetime
from reportlab.lib.pagesizes import A5
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
import os

class PageTransfert(ctk.CTkFrame):
    def __init__(self, parent, user_id):
        super().__init__(parent)
        self.user_id = user_id
        self.articles_transfert = []
        
        self.setup_ui()
        self.charger_magasins()
        
    def setup_ui(self):
        # Titre
        titre = ctk.CTkLabel(self, text="TRANSFERT DE STOCK", 
                            font=ctk.CTkFont(size=24, weight="bold"))
        titre.pack(pady=20)
        
        # Frame principal
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Frame formulaire
        form_frame = ctk.CTkFrame(main_frame)
        form_frame.pack(fill="x", padx=10, pady=10)
        
        # Date
        date_frame = ctk.CTkFrame(form_frame)
        date_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(date_frame, text="Date:", width=150).pack(side="left")
        self.entry_date = ctk.CTkEntry(date_frame, width=300)
        self.entry_date.pack(side="left", padx=5)
        self.entry_date.insert(0, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        
        # Référence
        ref_frame = ctk.CTkFrame(form_frame)
        ref_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(ref_frame, text="Référence:", width=150).pack(side="left")
        self.entry_ref = ctk.CTkEntry(ref_frame, width=300, state="readonly")
        self.entry_ref.pack(side="left", padx=5)
        self.generer_reference()
        
        # Magasin sortie
        mag_sortie_frame = ctk.CTkFrame(form_frame)
        mag_sortie_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(mag_sortie_frame, text="De (Magasin):", width=150).pack(side="left")
        self.combo_mag_sortie = ctk.CTkComboBox(mag_sortie_frame, width=300, values=[""])
        self.combo_mag_sortie.pack(side="left", padx=5)
        
        # Magasin entrée
        mag_entree_frame = ctk.CTkFrame(form_frame)
        mag_entree_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(mag_entree_frame, text="A (Magasin):", width=150).pack(side="left")
        self.combo_mag_entree = ctk.CTkComboBox(mag_entree_frame, width=300, values=[""])
        self.combo_mag_entree.pack(side="left", padx=5)
        
        # Description
        desc_frame = ctk.CTkFrame(form_frame)
        desc_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(desc_frame, text="Description:", width=150).pack(side="left")
        self.entry_description = ctk.CTkEntry(desc_frame, width=300)
        self.entry_description.pack(side="left", padx=5)
        
        # Séparateur
        separator1 = ctk.CTkFrame(form_frame, height=2, fg_color="gray")
        separator1.pack(fill="x", padx=10, pady=15)
        
        # Article
        article_frame = ctk.CTkFrame(form_frame)
        article_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(article_frame, text="Article:", width=150).pack(side="left")
        self.entry_code_article = ctk.CTkEntry(article_frame, width=100, state="readonly")
        self.entry_code_article.pack(side="left", padx=5)
        self.entry_nom_article = ctk.CTkEntry(article_frame, width=200, state="readonly")
        self.entry_nom_article.pack(side="left", padx=5)
        btn_recherche = ctk.CTkButton(article_frame, text="🔍", width=40, 
                                      command=self.rechercher_article)
        btn_recherche.pack(side="left", padx=5)
        
        # Unité
        unite_frame = ctk.CTkFrame(form_frame)
        unite_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(unite_frame, text="Unité:", width=150).pack(side="left")
        self.entry_unite = ctk.CTkEntry(unite_frame, width=300, state="readonly")
        self.entry_unite.pack(side="left", padx=5)
        
        # Quantité
        qte_frame = ctk.CTkFrame(form_frame)
        qte_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(qte_frame, text="Quantité:", width=150).pack(side="left")
        self.entry_quantite = ctk.CTkEntry(qte_frame, width=300)
        self.entry_quantite.pack(side="left", padx=5)
        
        # Bouton Ajouter (Stocké comme attribut pour être désactivé/activé)
        self.btn_ajouter = ctk.CTkButton(form_frame, text="Ajouter", 
                                    command=self.ajouter_article, height=40)
        self.btn_ajouter.pack(pady=10)
        
        # Treeview
        tree_frame = ctk.CTkFrame(main_frame)
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(tree_frame)
        scrollbar.pack(side="right", fill="y")
        
        # Colonnes
        columns = ("Code", "Article", "Unité", "Quantité")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", 
                                 yscrollcommand=scrollbar.set, height=10)
        scrollbar.config(command=self.tree.yview)
        
        # Configuration colonnes
        self.tree.heading("Code", text="Code Article")
        self.tree.heading("Article", text="Nom Article")
        self.tree.heading("Unité", text="Unité")
        self.tree.heading("Quantité", text="Quantité")
        
        self.tree.column("Code", width=120)
        self.tree.column("Article", width=250)
        self.tree.column("Unité", width=100)
        self.tree.column("Quantité", width=100)
        
        self.tree.pack(fill="both", expand=True)
        
        # Bouton Supprimer (Stocké comme attribut)
        self.btn_supprimer = ctk.CTkButton(tree_frame, text="Supprimer ligne", 
                                      command=self.supprimer_ligne, fg_color="red")
        self.btn_supprimer.pack(pady=5)
        
        # Boutons action
        btn_frame = ctk.CTkFrame(main_frame)
        btn_frame.pack(fill="x", padx=10, pady=10)
        
        # Bouton Enregistrer (Stocké comme attribut)
        self.btn_enregistrer = ctk.CTkButton(btn_frame, text="Enregistrer", 
                                        command=self.enregistrer_transfert,
                                        height=40, fg_color="green")
        self.btn_enregistrer.pack(side="left", padx=5, expand=True, fill="x")
        
        # NOUVEAU BOUTON : Charger Transfert
        self.btn_charger = ctk.CTkButton(btn_frame, text="Charger Transfert", 
                                    command=self.ouvrir_fenetre_chargement, height=40,
                                    fg_color="orange")
        self.btn_charger.pack(side="left", padx=5, expand=True, fill="x")
        
        # Bouton Nouveau
        self.btn_nouveau = ctk.CTkButton(btn_frame, text="Nouveau", 
                                    command=self.nouveau_transfert, height=40)
        self.btn_nouveau.pack(side="left", padx=5, expand=True, fill="x")
        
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
    
    def get_connection(self):
        return self.connect_db()
    
    def generer_reference(self):
        try:
            conn = self.get_connection()
            if not conn:
                return
            
            cur = conn.cursor()
            
            annee = datetime.now().year
            cur.execute("""
                SELECT reftransfert FROM tb_transfert 
                WHERE reftransfert LIKE %s 
                ORDER BY reftransfert DESC LIMIT 1
            """, (f"{annee}-TRA-%",))
            
            result = cur.fetchone()
            if result:
                # Assurez-vous que la référence est bien au format "YYYY-TRA-NNNNN"
                parts = result[0].split('-')
                if len(parts) == 3 and parts[1] == 'TRA':
                    try:
                        dernier_num = int(parts[2])
                        nouveau_num = dernier_num + 1
                    except ValueError:
                        # Si le numéro n'est pas un entier valide
                        nouveau_num = 1
                else:
                    nouveau_num = 1
            else:
                nouveau_num = 1
                
            reference = f"{annee}-TRA-{nouveau_num:05d}"
            self.entry_ref.configure(state="normal")
            self.entry_ref.delete(0, "end")
            self.entry_ref.insert(0, reference)
            self.entry_ref.configure(state="readonly")
            
            cur.close()
            conn.close()
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur génération référence: {str(e)}")
    
    def charger_magasins(self):
        try:
            conn = self.get_connection()
            if not conn:
                return
            
            cur = conn.cursor()
            
            cur.execute("SELECT idmag, designationmag FROM tb_magasin WHERE deleted = 0")
            magasins = cur.fetchall()
            
            self.magasins_data = {mag[1]: mag[0] for mag in magasins}
            mag_list = list(self.magasins_data.keys())
            
            self.combo_mag_sortie.configure(values=mag_list)
            self.combo_mag_entree.configure(values=mag_list)
            
            if mag_list:
                self.combo_mag_sortie.set(mag_list[0])
                self.combo_mag_entree.set(mag_list[0])
            
            cur.close()
            conn.close()
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur chargement magasins: {str(e)}")
    
    def rechercher_article(self):
        # Fenêtre de recherche
        search_win = ctk.CTkToplevel(self)
        search_win.title("Rechercher Article")
        search_win.geometry("800x500")
        search_win.grab_set()
        
        # Champ recherche
        search_frame = ctk.CTkFrame(search_win)
        search_frame.pack(fill="x", padx=10, pady=10)
        
        ctk.CTkLabel(search_frame, text="Rechercher:").pack(side="left", padx=5)
        entry_search = ctk.CTkEntry(search_frame, width=300)
        entry_search.pack(side="left", padx=5)
        
        # Treeview articles
        tree_frame = ctk.CTkFrame(search_win)
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        scrollbar = ttk.Scrollbar(tree_frame)
        scrollbar.pack(side="right", fill="y")
        
        columns = ("ID", "Code", "Nom", "Unité", "IDUnite")
        tree_articles = ttk.Treeview(tree_frame, columns=columns, show="headings",
                                    yscrollcommand=scrollbar.set)
        scrollbar.config(command=tree_articles.yview)
        
        tree_articles.heading("Code", text="Code")
        tree_articles.heading("Nom", text="Nom Article")
        tree_articles.heading("Unité", text="Unité")
        
        tree_articles.column("ID", width=0, stretch=False)
        tree_articles.column("Code", width=120)
        tree_articles.column("Nom", width=300)
        tree_articles.column("Unité", width=100)
        tree_articles.column("IDUnite", width=0, stretch=False)
        
        tree_articles["displaycolumns"] = ("Code", "Nom", "Unité")
        tree_articles.pack(fill="both", expand=True)
        
        def charger_articles(filtre=""):
            try:
                tree_articles.delete(*tree_articles.get_children())
                conn = self.get_connection()
                if not conn:
                    return
                
                cur = conn.cursor()
                
                # Correction pour utiliser la jointure LEFT JOIN correcte pour l'unité par défaut/principale
                # J'ai supposé que le code article se trouve dans la table unité.
                query = """
                    SELECT a.idarticle, u.codearticle, a.designation, 
                           u.designationunite, u.idunite
                    FROM tb_article a
                    LEFT JOIN tb_unite u ON a.idarticle = u.idarticle  -- Supposons une colonne isdefault pour l'unité principale
                    WHERE a.deleted = 0
                """
                # Note: Si la structure de votre DB est différente (i.e. codearticle est dans tb_article), cette requête est à ajuster.
                
                if filtre:
                    query = """
                        SELECT a.idarticle, u.codearticle, a.designation, 
                               u.designationunite, u.idunite
                        FROM tb_article a
                        LEFT JOIN tb_unite u ON a.idarticle = u.idarticle 
                        WHERE a.deleted = 0
                          AND (LOWER(u.codearticle) LIKE LOWER(%s) OR LOWER(a.designation) LIKE LOWER(%s))
                    """
                    cur.execute(query, (f"%{filtre}%", f"%{filtre}%"))
                else:
                    cur.execute(query)
                
                articles = cur.fetchall()
                for art in articles:
                    tree_articles.insert("", "end", values=art)
                
                cur.close()
                conn.close()
            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur chargement articles: {str(e)}")
        
        def rechercher():
            charger_articles(entry_search.get())
        
        def selectionner():
            selection = tree_articles.selection()
            if selection:
                item = tree_articles.item(selection[0])
                values = item['values']
                
                self.article_selectionne = {
                    'id': values[0],
                    'code': values[1] if values[1] else "N/A", # Gérer le cas où code est NULL
                    'nom': values[2],
                    'unite': values[3] if values[3] else "N/A", # Gérer le cas où unité est NULL
                    'idunite': values[4] # ID Unité (peut être NULL si pas d'unité par défaut)
                }
                
                self.entry_code_article.configure(state="normal")
                self.entry_code_article.delete(0, "end")
                self.entry_code_article.insert(0, self.article_selectionne['code'])
                self.entry_code_article.configure(state="readonly")
                
                self.entry_nom_article.configure(state="normal")
                self.entry_nom_article.delete(0, "end")
                self.entry_nom_article.insert(0, self.article_selectionne['nom'])
                self.entry_nom_article.configure(state="readonly")
                
                self.entry_unite.configure(state="normal")
                self.entry_unite.delete(0, "end")
                self.entry_unite.insert(0, self.article_selectionne['unite'])
                self.entry_unite.configure(state="readonly")
                
                search_win.destroy()
        
        btn_rechercher = ctk.CTkButton(search_frame, text="Rechercher", 
                                       command=rechercher)
        btn_rechercher.pack(side="left", padx=5)
        
        btn_selectionner = ctk.CTkButton(search_win, text="Sélectionner", 
                                         command=selectionner)
        btn_selectionner.pack(pady=10)
        
        charger_articles()
        entry_search.bind("<Return>", lambda e: rechercher())
        tree_articles.bind("<Double-1>", lambda e: selectionner())
        
    def verifier_stock_disponible(self, id_article, id_magasin):
        """Calcule le stock disponible pour un article dans un magasin donné."""
        try:
            conn = self.get_connection()
            if not conn:
                return 0
            
            cur = conn.cursor()
            
            # Calcul du stock : Entrées (qttransfertentree) - Sorties (qttransfertsortie)
            # On filtre par article, magasin et on ignore les lignes supprimées
            query = """
                SELECT 
                    SUM(qttransfertentree) - SUM(qttransfertsortie) as solde
                FROM tb_transfertdetail 
                WHERE idarticle = %s 
                  AND (idmagentree = %s OR idmagsortie = %s)
                  AND deleted = 0
            """
            # Note : Cette requête est un exemple. Si vous avez une table 'tb_stock' 
            # avec une colonne 'quantite', utilisez : 
            # SELECT quantite FROM tb_stock WHERE idarticle = %s AND idmagasin = %s
            
            cur.execute(query, (id_article, id_magasin, id_magasin))
            result = cur.fetchone()
            
            cur.close()
            conn.close()
            
            return float(result[0]) if result and result[0] is not None else 0
            
        except Exception as e:
            print(f"Erreur lors de la vérification du stock : {e}")
            return 0
    
    def ajouter_article(self):
        # 1. Vérifications de base (Article et Unité)
        if not hasattr(self, 'article_selectionne'):
            messagebox.showwarning("Attention", "Veuillez sélectionner un article")
            return
            
        if not self.article_selectionne.get('idunite'):
             messagebox.showwarning("Attention", "Cet article n'a pas d'unité par défaut.")
             return
        
        # 2. Vérification de la saisie quantité
        try:
            quantite_saisie = float(self.entry_quantite.get())
            if quantite_saisie <= 0:
                messagebox.showwarning("Attention", "La quantité doit être supérieure à 0")
                return
        except ValueError:
            messagebox.showwarning("Attention", "Quantité invalide")
            return

        # 3. VERIFICATION DU STOCK (BLOCAGE)
        mag_sortie_nom = self.combo_mag_sortie.get()
        if not mag_sortie_nom:
            messagebox.showwarning("Attention", "Sélectionnez le magasin de sortie")
            return

        id_mag_sortie = self.magasins_data[mag_sortie_nom]
        id_article = self.article_selectionne['id']
        
        stock_actuel = self.verifier_stock_disponible(id_article, id_mag_sortie)
        
        if quantite_saisie > stock_actuel:
            messagebox.showerror("Stock Insuffisant", 
                f"Transfert impossible.\n\n"
                f"Article : {self.article_selectionne['nom']}\n"
                f"Stock disponible : {stock_actuel}\n"
                f"Quantité demandée : {quantite_saisie}")
            return # Sortie de la fonction sans ajouter au Treeview

        # 4. Ajout au Treeview et à la liste si stock suffisant
        self.tree.insert("", "end", values=(
            self.article_selectionne['code'],
            self.article_selectionne['nom'],
            self.article_selectionne['unite'],
            quantite_saisie
        ))
        
        self.articles_transfert.append({
            'idarticle': self.article_selectionne['id'],
            'idunite': self.article_selectionne['idunite'],
            'code': self.article_selectionne['code'],
            'nom': self.article_selectionne['nom'],
            'unite': self.article_selectionne['unite'],
            'quantite': quantite_saisie
        })
        
        # Réinitialisation des champs de saisie
        self.reinitialiser_champs_article()
    
    def supprimer_ligne(self):
        selection = self.tree.selection()
        if selection:
            index = self.tree.index(selection[0])
            self.tree.delete(selection[0])
            del self.articles_transfert[index]
    
    def enregistrer_transfert(self):
        if not self.articles_transfert:
            messagebox.showwarning("Attention", "Aucun article dans le transfert")
            return
        
        mag_sortie = self.combo_mag_sortie.get()
        mag_entree = self.combo_mag_entree.get()
        
        if not mag_sortie or not mag_entree:
            messagebox.showwarning("Attention", "Sélectionnez les magasins")
            return
        
        if mag_sortie == mag_entree:
            messagebox.showwarning("Attention", "Les magasins doivent être différents")
            return
        
        try:
            conn = self.get_connection()
            if not conn:
                return
            
            cur = conn.cursor()
            
            # Insérer transfert
            cur.execute("""
                INSERT INTO tb_transfert 
                (reftransfert, iduser, idmagsortie, idmagentree, dateregistre, description, deleted)
                VALUES (%s, %s, %s, %s, %s, %s, 0)
                RETURNING idtransfert
            """, (
                self.entry_ref.get(),
                self.user_id,
                self.magasins_data[mag_sortie],
                self.magasins_data[mag_entree],
                self.entry_date.get(),
                self.entry_description.get()
            ))
            
            idtransfert = cur.fetchone()[0]
            
            # Insérer détails
            for art in self.articles_transfert:
                cur.execute("""
                    INSERT INTO tb_transfertdetail 
                    (idarticle, idunite, qttransfert, qttransfertsortie, qttransfertentree,
                     deleted, idtransfert, idmagsortie, idmagentree)
                    VALUES (%s, %s, %s, %s, %s, 0, %s, %s, %s)
                """, (
                    art['idarticle'],
                    art['idunite'],
                    art['quantite'],
                    art['quantite'],
                    art['quantite'],
                    idtransfert,
                    self.magasins_data[mag_sortie],
                    self.magasins_data[mag_entree]
                ))
            
            conn.commit()
            cur.close()
            conn.close()
            
            messagebox.showinfo("Succès", "Transfert enregistré avec succès")
            self.imprimer_transfert(idtransfert)
            self.nouveau_transfert()
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur enregistrement: {str(e)}")
    
    def imprimer_transfert(self, idtransfert):
        try:
            conn = self.get_connection()
            if not conn:
                return
            
            cur = conn.cursor()
            
            # Infos société
            cur.execute("SELECT * FROM tb_infosociete LIMIT 1")
            info_societe = cur.fetchone()
            
            # Infos transfert
            cur.execute("""
                SELECT t.*, u.username, 
                       ms.designationmag as mag_sortie,
                       me.designationmag as mag_entree
                FROM tb_transfert t
                LEFT JOIN tb_users u ON t.iduser = u.iduser
                LEFT JOIN tb_magasin ms ON t.idmagsortie = ms.idmag
                LEFT JOIN tb_magasin me ON t.idmagentree = me.idmag
                WHERE t.idtransfert = %s
            """, (idtransfert,))
            
            transfert = cur.fetchone()
            
            # Détails transfert
            cur.execute("""
                SELECT u.codearticle, a.designation, u.designationunite, td.qttransfert
                FROM tb_transfertdetail td
                LEFT JOIN tb_article a ON td.idarticle = a.idarticle
                LEFT JOIN tb_unite u ON td.idunite = u.idunite
                WHERE td.idtransfert = %s
            """, (idtransfert,))
            
            details = cur.fetchall()
            
            cur.close()
            conn.close()
            
            # Générer PDF
            filename = f"Transfert_{transfert[1]}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            doc = SimpleDocTemplate(filename, pagesize=A5)
            elements = []
            styles = getSampleStyleSheet()
            
            # Style personnalisé
            titre_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=14,
                textColor=colors.HexColor('#1f77b4'),
                spaceAfter=12,
                alignment=TA_CENTER
            )
            
            # En-tête société
            if info_societe:
                elements.append(Paragraph(f"<b>{info_societe[1]}</b>", titre_style))
                elements.append(Paragraph(f"{info_societe[2]}", styles['Normal']))
                elements.append(Paragraph(f"Tél: {info_societe[3]}", styles['Normal']))
                elements.append(Spacer(1, 10*mm))
            
            # Titre document
            elements.append(Paragraph("<b>BON DE TRANSFERT</b>", titre_style))
            elements.append(Spacer(1, 5*mm))
            
            # Infos transfert
            info_data = [
                ['Référence:', transfert[1]],
                ['Date:', str(transfert[5])],
                ['De:', transfert[8]],
                ['A:', transfert[9]],
                ['Utilisateur:', transfert[7]],
                ['Description:', transfert[6] or '']
            ]
            
            info_table = Table(info_data, colWidths=[40*mm, 80*mm])
            info_table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ]))
            
            elements.append(info_table)
            elements.append(Spacer(1, 5*mm))
            
            # Table articles
            data = [['Code', 'Article', 'Unité', 'Quantité']]
            for detail in details:
                data.append([detail[0], detail[1], detail[2], str(detail[3])])
            
            table = Table(data, colWidths=[30*mm, 50*mm, 20*mm, 20*mm])
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
            ]))
            
            elements.append(table)
            
            doc.build(elements)
            
            # Ouvrir le PDF
            os.startfile(filename)
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur impression: {str(e)}")
            
    def desactiver_edition(self):
        """Désactive l'édition des champs et des boutons d'ajout/suppression quand 
           un ancien transfert est chargé."""
        self.entry_date.configure(state="readonly")
        self.entry_description.configure(state="readonly")
        self.combo_mag_sortie.configure(state="readonly")
        self.combo_mag_entree.configure(state="readonly")
        
        # Désactiver les boutons d'action
        self.btn_ajouter.configure(state="disabled")
        self.btn_supprimer.configure(state="disabled")
        self.btn_enregistrer.configure(state="disabled")
        
    def activer_edition(self):
        """Active l'édition des champs et des boutons d'action pour un nouveau transfert."""
        self.entry_date.configure(state="normal")
        self.entry_description.configure(state="normal")
        self.combo_mag_sortie.configure(state="normal")
        self.combo_mag_entree.configure(state="normal")
        
        # Activer les boutons d'action
        self.btn_ajouter.configure(state="normal") 
        self.btn_supprimer.configure(state="normal") 
        self.btn_enregistrer.configure(state="normal") 

    def ouvrir_fenetre_chargement(self):
        """Ouvre une fenêtre pour rechercher et charger un transfert existant."""
        
        load_win = ctk.CTkToplevel(self)
        load_win.title("Charger un Transfert Existant")
        load_win.geometry("900x600")
        load_win.grab_set()
        
        # Frame de recherche
        search_frame = ctk.CTkFrame(load_win)
        search_frame.pack(fill="x", padx=10, pady=10)
        
        ctk.CTkLabel(search_frame, text="Référence/Magasin:").pack(side="left", padx=5)
        entry_search = ctk.CTkEntry(search_frame, width=300)
        entry_search.pack(side="left", padx=5)
        
        btn_rechercher = ctk.CTkButton(search_frame, text="Rechercher", 
                                       command=lambda: charger_transferts(entry_search.get()))
        btn_rechercher.pack(side="left", padx=5)
        
        # Treeview des transferts
        tree_frame = ctk.CTkFrame(load_win)
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        scrollbar = ttk.Scrollbar(tree_frame)
        scrollbar.pack(side="right", fill="y")
        
        columns = ("ID", "Référence", "Date", "Mag. Sortie", "Mag. Entrée", "Utilisateur")
        self.tree_transferts = ttk.Treeview(tree_frame, columns=columns, show="headings",
                                    yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.tree_transferts.yview)
        
        self.tree_transferts.heading("Référence", text="Référence")
        self.tree_transferts.heading("Date", text="Date")
        self.tree_transferts.heading("Mag. Sortie", text="De (Magasin)")
        self.tree_transferts.heading("Mag. Entrée", text="À (Magasin)")
        self.tree_transferts.heading("Utilisateur", text="Utilisateur")
        
        self.tree_transferts.column("ID", width=0, stretch=False)
        self.tree_transferts.column("Référence", width=150)
        self.tree_transferts.column("Date", width=150)
        self.tree_transferts.column("Mag. Sortie", width=150)
        self.tree_transferts.column("Mag. Entrée", width=150)
        self.tree_transferts.column("Utilisateur", width=100)
        
        self.tree_transferts["displaycolumns"] = ("Référence", "Date", "Mag. Sortie", "Mag. Entrée", "Utilisateur")
        self.tree_transferts.pack(fill="both", expand=True)
        
        def charger_transferts(filtre=""):
            try:
                self.tree_transferts.delete(*self.tree_transferts.get_children())
                conn = self.get_connection()
                if not conn:
                    return
                
                cur = conn.cursor()
                
                query = """
                    SELECT t.idtransfert, t.reftransfert, t.dateregistre, 
                           ms.designationmag as mag_sortie, me.designationmag as mag_entree, 
                           u.username
                    FROM tb_transfert t
                    LEFT JOIN tb_magasin ms ON t.idmagsortie = ms.idmag
                    LEFT JOIN tb_magasin me ON t.idmagentree = me.idmag
                    LEFT JOIN tb_users u ON t.iduser = u.iduser
                    WHERE t.deleted = 0
                """
                params = []
                if filtre:
                    query += """ AND (LOWER(t.reftransfert) LIKE LOWER(%s) OR 
                                  LOWER(ms.designationmag) LIKE LOWER(%s) OR 
                                  LOWER(me.designationmag) LIKE LOWER(%s))"""
                    params.extend([f"%{filtre}%", f"%{filtre}%", f"%{filtre}%"])
                
                query += " ORDER BY t.dateregistre DESC"
                
                cur.execute(query, tuple(params))
                
                transferts = cur.fetchall()
                for trf in transferts:
                    self.tree_transferts.insert("", "end", values=trf)
                
                cur.close()
                conn.close()
            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur chargement transferts: {str(e)}")
        
        def selectionner_transfert():
            selection = self.tree_transferts.selection()
            if selection:
                item = self.tree_transferts.item(selection[0])
                id_transfert = item['values'][0]
                self.charger_transfert_selectionne(id_transfert)
                load_win.destroy()

        btn_selectionner = ctk.CTkButton(load_win, text="Charger la sélection", 
                                         command=selectionner_transfert)
        btn_selectionner.pack(pady=10)
        
        charger_transferts()
        entry_search.bind("<Return>", lambda e: charger_transferts(entry_search.get()))
        self.tree_transferts.bind("<Double-1>", lambda e: selectionner_transfert())


    def charger_transfert_selectionne(self, idtransfert):
        """Charge les détails du transfert sélectionné dans l'interface principale."""
        try:
            conn = self.get_connection()
            if not conn:
                return

            cur = conn.cursor()

            # 1. Infos transfert principal
            cur.execute("""
                SELECT t.reftransfert, t.dateregistre, t.description, 
                       ms.designationmag, me.designationmag, t.idmagsortie, t.idmagentree
                FROM tb_transfert t
                LEFT JOIN tb_magasin ms ON t.idmagsortie = ms.idmag
                LEFT JOIN tb_magasin me ON t.idmagentree = me.idmag
                WHERE t.idtransfert = %s
            """, (idtransfert,))
            transfert = cur.fetchone()

            if not transfert:
                messagebox.showwarning("Attention", "Transfert non trouvé.")
                cur.close()
                conn.close()
                return

            # On commence un nouveau transfert pour vider l'interface, sans générer de nouvelle référence
            self.nouveau_transfert(is_loading=True)

            # Remplir les champs principaux (en mode lecture seule pour la référence)
            self.entry_ref.configure(state="normal")
            self.entry_ref.delete(0, "end")
            self.entry_ref.insert(0, transfert[0]) # Référence
            self.entry_ref.configure(state="readonly")
            
            self.entry_date.delete(0, "end")
            self.entry_date.insert(0, str(transfert[1])) # Date
            
            self.entry_description.delete(0, "end")
            self.entry_description.insert(0, transfert[2] or '') # Description

            self.combo_mag_sortie.set(transfert[3]) # Magasin Sortie
            self.combo_mag_entree.set(transfert[4]) # Magasin Entrée
            
            # 2. Détails des articles
            cur.execute("""
                SELECT td.idarticle, td.idunite, u.codearticle, a.designation, u.designationunite, td.qttransfert
                FROM tb_transfertdetail td
                LEFT JOIN tb_article a ON td.idarticle = a.idarticle
                LEFT JOIN tb_unite u ON td.idunite = u.idunite
                WHERE td.idtransfert = %s AND td.deleted = 0
            """, (idtransfert,))
            details = cur.fetchall()

            # Remplir le Treeview et la liste interne
            self.articles_transfert = []
            for det in details:
                # Format: (idart, idunite, code, nom, unite, qte)
                
                # Treeview (pour l'affichage)
                self.tree.insert("", "end", values=(det[2], det[3], det[4], det[5]))
                
                # Liste interne (pour la gestion)
                self.articles_transfert.append({
                    'idarticle': det[0],
                    'idunite': det[1],
                    'code': det[2],
                    'nom': det[3],
                    'unite': det[4],
                    'quantite': det[5]
                })

            messagebox.showinfo("Succès", f"Transfert {transfert[0]} chargé. Mode Lecture Seule.")
            
            # Verrouiller l'enregistrement
            self.desactiver_edition()

            cur.close()
            conn.close()

        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement du transfert: {str(e)}")
    
    def nouveau_transfert(self, is_loading=False):
        # Réinitialiser tous les champs
        self.entry_date.delete(0, "end")
        self.entry_date.insert(0, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self.entry_description.delete(0, "end")
        self.entry_quantite.delete(0, "end")
        
        self.entry_code_article.configure(state="normal")
        self.entry_code_article.delete(0, "end")
        self.entry_code_article.configure(state="readonly")
        
        self.entry_nom_article.configure(state="normal")
        self.entry_nom_article.delete(0, "end")
        self.entry_nom_article.configure(state="readonly")
        
        self.entry_unite.configure(state="normal")
        self.entry_unite.delete(0, "end")
        self.entry_unite.configure(state="readonly")
        
        # Vider le treeview
        self.tree.delete(*self.tree.get_children())
        self.articles_transfert = []
        
        # Nouvelle référence
        if not is_loading: # On ne génère une nouvelle référence que si on commence vraiment un nouveau transfert
            self.generer_reference()
            self.activer_edition() # Réactiver l'édition


# Exemple d'utilisation
if __name__ == "__main__":
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    
    root = ctk.CTk()
    root.title("Transfert de Stock")
    root.geometry("600x800")
    
    # ID utilisateur (à récupérer depuis votre système d'authentification)
    user_id = 1
    
    app = PageTransfert(root, user_id)
    app.pack(fill="both", expand=True)
    
    root.mainloop()