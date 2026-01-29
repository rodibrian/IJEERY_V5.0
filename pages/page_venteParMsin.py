import customtkinter as ctk
from tkinter import messagebox, ttk, simpledialog
import psycopg2
import json
from datetime import datetime
import calendar 
from typing import Optional, Dict, Any, List
import traceback 
import os
import sys # Ajouté pour open_file sur Linux/macOS
import textwrap # Ajouté pour le formatage du ticket de caisse
import winsound

# --- NOUVELLES IMPORTATIONS POUR L'IMPRESSION ---
from reportlab.lib.pagesizes import A5, landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors

from pages.page_avoir import PageAvoir
from pages.page_proforma import PageCommandeCli

class PasswordDialog(ctk.CTkToplevel):
    def __init__(self, title, text):
        super().__init__()
        self.title(title)
        self.geometry("300x150")
        self.result = None
        
        self.label = ctk.CTkLabel(self, text=text)
        self.label.pack(pady=10)
        
        self.entry = ctk.CTkEntry(self, show="*") # Masque la saisie
        self.entry.pack(pady=5)
        self.entry.focus_set()
        
        self.btn = ctk.CTkButton(self, text="Valider", command=self.ok)
        self.btn.pack(pady=10)
        
        self.grab_set()
        self.wait_window()

    def ok(self):
        self.result = self.entry.get()
        self.destroy()

# -----------------------------------------------

# ==============================================================================
# FONCTION UTILITAIRE : CONVERSION NOMBRE EN LETTRES (FRANÇAIS)
# ==============================================================================

def nombre_en_lettres_fr(montant: float) -> str:
    """
    Convertit un montant numérique en sa représentation en lettres en français.
    Gère les Millions et les Milliers correctement.
    """
    from math import floor
    
    if montant is None: return ""
    
    try:
        montant = round(float(montant), 2)
    except ValueError:
        return ""

    unites = ["", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf"]
    dix_a_dixneuf = ["dix", "onze", "douze", "treize", "quatorze", "quinze", "seize"]
    dizaines = ["", "dix", "vingt", "trente", "quarante", "cinquante", "soixante", "soixante", "quatre-vingt", "quatre-vingt"]
    
    def convertir_nombre_simple(n):
        if n == 0: return ""
        texte = []
        
        # Unités (0-9)
        if n < 10:
            texte.append(unites[n])
        # 10-16
        elif n < 17:
            texte.append(dix_a_dixneuf[n - 10])
        # 17-19
        elif n < 20:
            texte.append("dix-" + unites[n - 10])
        # 20-99 (simplifié)
        elif n < 100:
            d = n // 10
            u = n % 10
            
            partie_dizaine = dizaines[d]
            if (d == 2 or d > 6) and u == 1: # 21, 71, 91 (simplifié)
                 partie_dizaine += " et"
            
            texte.append(partie_dizaine)
            if u > 0:
                if d == 7 or d == 9: # 70-79, 90-99
                    texte.append("-" + convertir_nombre_simple(n - (d * 10)))
                else:
                    texte.append("-" + unites[u])
        
        return "".join(texte).replace("--", "-") # Corrige double trait d'union

    def convertir_bloc(n):
        if n == 0: return ""
        if n < 100: return convertir_nombre_simple(n)
        
        texte = []
        c = n // 100
        r = n % 100
        
        if c == 1: texte.append("cent")
        else: 
            texte.append(convertir_nombre_simple(c) + "-cent")
            if r == 0: texte[-1] += "s" # Quatre-cents
        
        if r > 0:
            texte.append("-" + convertir_bloc(r))

        return "".join(texte).replace("un-cent", "cent") # Corrige 'un-cent' -> 'cent'
    
    entier = floor(montant)
    centimes = int(round((montant - entier) * 100))
    
    # ====================================================================
    # Gestion des blocs Millions, Milliers, Unités
    # ====================================================================
    million = entier // 1_000_000
    mille_reste = (entier % 1_000_000) // 1_000 
    reste_unites = entier % 1_000 
    
    resultat = []
    
    # 1. MILLIONS
    if million > 0:
        lettres_million = convertir_bloc(million)
        bloc_million = "million"
        if million > 1: bloc_million += "s"
        resultat.append(f"{lettres_million} {bloc_million}")
    
    # 2. MILLIERS (0 à 999)
    if mille_reste > 0:
        lettres_mille = convertir_bloc(mille_reste)
        resultat.append(f"{lettres_mille} mille")
    
    # 3. UNITÉS (0 à 999)
    if reste_unites > 0:
        resultat.append(convertir_bloc(reste_unites))
    
    # 4. CAS SPECIAL: ZÉRO
    if entier == 0 and centimes == 0 and not resultat:
        resultat.append("zéro")

    
    # Monnaie
    result_str = " ".join(resultat).strip().replace("  ", " ").replace("-", " ") 
    if not result_str: result_str = "zéro"
    
    unite_monetaire = "Ariary" # Assurez-vous que cette unité est correcte (était "Francs" dans le code précédent)
    result_str += " " + unite_monetaire
    
    # Centimes
    if centimes > 0:
        centime_lettres = convertir_bloc(centimes)
        centime_monetaire = "centimes"
        centime_lettres = centime_lettres.replace("-", " ")
        result_str += " et " + centime_lettres + " " + centime_monetaire

    return result_str.capitalize().replace(" et-", " et ")
    
# ==============================================================================

# ==============================================================================
# CLASSE UTILITAIRE : DIALOGUE DE CHOIX D'IMPRESSION (CTKTOPLEVEL)
# ==============================================================================
class SimpleDialogWithChoice(ctk.CTkToplevel):
    """Dialogue modal personnalisé pour choisir le format d'impression."""
    def __init__(self, master, title, message):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.grab_set()
        
        self.result = None
        self.choice = ctk.StringVar(self, value="A5 PDF (Paysage)")
        
        # UI
        ctk.CTkLabel(self, text=message, wraplength=350, justify="left").pack(pady=10, padx=20)
        
        frame_radio = ctk.CTkFrame(self)
        frame_radio.pack(pady=5, padx=20, fill="x")
        
        self.radio_pdf = ctk.CTkRadioButton(frame_radio, text="A5 PDF (Paysage)", variable=self.choice, value="A5 PDF (Paysage)")
        self.radio_pdf.pack(pady=5, padx=10, anchor="w")
        
        self.radio_ticket = ctk.CTkRadioButton(frame_radio, text="Ticket de Caisse 80mm", variable=self.choice, value="Ticket 80mm")
        self.radio_ticket.pack(pady=5, padx=10, anchor="w")
        
        # Boutons
        frame_buttons = ctk.CTkFrame(self)
        frame_buttons.pack(pady=10, padx=20)
        
        ctk.CTkButton(frame_buttons, text="Annuler", command=self.cancel, fg_color="#d32f2f", hover_color="#b71c1c").pack(side="left", padx=5)
        ctk.CTkButton(frame_buttons, text="Imprimer", command=self.ok, fg_color="#00695c", hover_color="#004d40").pack(side="right", padx=5)
        
        self.wait_window(self)

    def ok(self):
        self.result = self.choice.get()
        self.grab_release()
        self.destroy()

    def cancel(self):
        self.result = None
        self.grab_release()
        self.destroy()
# ==============================================================================


# --- Configuration de CustomTkinter ---
ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class PageVenteParMsin(ctk.CTkFrame):
    """
    Fenêtre de gestion des ventes de stock.
    """
    def __init__(self, master: ctk.CTkFrame, id_user_connecte: Optional[int] = None) -> None:
        super().__init__(master)
        if id_user_connecte is None:
            messagebox.showerror("Erreur", "Aucun utilisateur connecté. Veuillez vous reconnecter.")
            self.id_user_connecte = None
        else:
            self.id_user_connecte = id_user_connecte
            print(f"✅ Utilisateur connecté - ID: {self.id_user_connecte}")
        self.id_user_connecte = id_user_connecte 
        self.conn: Optional[psycopg2.connection] = None
        self.article_selectionne = None
        self.detail_vente = []
        self.index_ligne_selectionnee = None
        self.magasin_map = {}
        self.magasin_ids = []
        self.client_map = {}
        self.client_ids = []
        self.infos_societe: Dict[str, Any] = {}
        self.derniere_idvente_enregistree: Optional[int] = None
    
        self.mode_modification = False
        self.idvente_charge = None
        self.details_proforma_a_ajouter: Optional[List[Dict]] = None # NOUVEAU: Stocke temporairement les lignes du proforma
        self.details_proforma_a_ajouter_idprof: Optional[int] = None # NOUVEAU: ID du proforma chargé
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)
        self.grid_rowconfigure(3, weight=0)
        
        self.setup_ui()
        self.generer_reference()
        self.charger_magasins()
        self.charger_client()
        self.charger_infos_societe()
        self.conn = self.connect_db() 

    def connect_db(self):
        """Connexion à la base de données PostgreSQL (Méthode fournie par l'utilisateur)"""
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
        except psycopg2.Error as e:
            messagebox.showerror("Erreur de Base de Données", f"Impossible de se connecter à la base de données : {e}")
            return None
        
    
    # --- FONCTIONS DE FORMATAGE ET DE CALCUL DE STOCK ---
    def formater_nombre(self, nombre):
        """Formate un nombre avec séparateur de milliers (1.000.000,00)"""
        try:
            nombre = float(nombre) 
            # Utilise un formatage pour avoir des séparateurs de milliers
            formatted = "{:,.2f}".format(nombre).replace(',', '_TEMP_').replace('.', ',').replace('_TEMP_', '.')
            return formatted
        except:
            return "0,00"
    
    def parser_nombre(self, texte):
        """Convertit un nombre formaté (1.000.000,00) en float"""
        try:
            # Remplace le point de séparation des milliers et la virgule décimale par un point
            texte_clean = texte.replace('.', '').replace(',', '.')
            return float(texte_clean)
        except:
            return 0.0

    def get_article_price(self, idarticle, idunite):
        """Récupère le dernier prix unitaire pour l'article et l'unité donnés."""
        conn = self.conn   # <<< UTILISATION DE LA CONNEXION PRINCIPALE
        if not conn:
            return 0.0

        try:
            cursor = conn.cursor()

            # 1. Dernier prix dans tb_prix
            sql_prix = """
                SELECT COALESCE(prix) as prix FROM tb_prix 
                WHERE idarticle = %s AND idunite = %s 
                ORDER BY id DESC 
                LIMIT 1
            """
            cursor.execute(sql_prix, (idarticle, idunite))
            result = cursor.fetchone()

            if result and result[0] is not None and result[0] > 0:
                return float(result[0])

            # 2. Sinon, prixventeunite dans tb_unite
            sql_unite = """
                SELECT prix 
                FROM tb_unite 
                WHERE idarticle = %s AND idunite = %s 
                LIMIT 1
            """
            cursor.execute(sql_unite, (idarticle, idunite))
            result_unite = cursor.fetchone()

            if result_unite and result_unite[0] is not None:
                return float(result_unite[0])

            return 0.0

        except Exception as e:
            print("ERREUR get_article_price :", e)
            return 0.0

        finally:
            if 'cursor' in locals():
                cursor.close()

    
    def calculer_stock_article(self, idarticle, idunite, idmag=None):
        """
        Calcule le stock d'un article pour un magasin donné
        Prend en compte les conversions d'unités hiérarchiques
        """
        conn = self.connect_db()
        if not conn:
            return 0
    
        try:
            cursor = conn.cursor()
        
            # Récupérer toutes les unités de cet article avec leur qtunite
            # CORRECTION: On trie par idunite ASC. On suppose que les unités ont été créées
            # dans l'ordre hiérarchique (Base, N1, N2, ...) pour que la multiplication
            # cumulative pour le facteur de conversion soit correcte.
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
            # Le facteur indique combien d'unités de base = 1 unité courante
            facteurs_conversion = {}
        
            # L'unité de base a un facteur de 1
            facteurs_conversion[idunite_base] = 1.0
        
            # Pour les autres unités, calculer le facteur cumulatif
            facteur_cumul = 1.0
            for i, (id_unite, qt_unite) in enumerate(unites_article):
                if i == 0:
                    # Unité de base
                    facteurs_conversion[id_unite] = 1.0
                else:
                    # Chaque niveau : multiplier par qtunite (qui représente la quantité de l'unité précédente)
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
                query_avoir = f"""
                    SELECT COALESCE(SUM(qtlivrefrs), 0) 
                    FROM tb_livraisonfrs 
                    WHERE idarticle = %s AND idunite = %s {clause_mag}
                """
                cursor.execute(query_avoir, [idarticle, idunite_source] + params_mag)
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
    
    def charger_stocks(self):
        """Charge tous les stocks dans le Treeview"""
        # Créer/recréer le Treeview
        self.creer_treeview()
        
        # Vider le Treeview
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        conn = self.connect_db()
        if not conn:
            return
        
        try:
            cursor = conn.cursor()
            
            # Récupérer tous les articles avec leurs unités
            query = """
                SELECT DISTINCT 
                    a.idarticle, 
                    u.codearticle, 
                    a.designation, 
                    u.designationunite,
                    u.idunite,
                    COALESCE(p.prix, 0) as prix
                FROM tb_article a
                INNER JOIN tb_unite u ON a.idarticle = u.idarticle
                LEFT JOIN tb_prix p ON a.idarticle = p.idarticle AND u.idunite = p.idunite
                WHERE a.deleted = 0
                ORDER BY u.codearticle, a.designation
            """
            cursor.execute(query)
            articles = cursor.fetchall()
            
            # Pour chaque article, calculer le stock par magasin
            for article in articles:
                idarticle, code, designation, unite, idunite, prix = article
                
                # Calculer le stock pour chaque magasin
                stocks_magasins = []
                total_stock = 0
                
                for idmag, nom_mag in self.magasins:
                    stock = self.calculer_stock_article(idarticle, idunite, idmag)
                    stocks_magasins.append(stock)
                    total_stock += stock
                
                # Construire les valeurs pour le Treeview
                values = [
                    code or "",
                    designation or "",
                    unite or "",
                    self.formater_nombre(prix)
                ]
                
                # Ajouter les stocks par magasin
                for stock in stocks_magasins:
                    values.append(self.formater_nombre(stock))
                
                # Ajouter le total
                values.append(self.formater_nombre(total_stock))
                
                # Déterminer le tag (stock bas ou ok)
                # TODO: Comparer avec qtalert de tb_stock si nécessaire
                tag = 'stock_ok' if total_stock > 0 else 'stock_bas'
                
                # Insérer dans le Treeview
                self.tree.insert("", "end", values=values, tags=(tag,))
            
            # Mettre à jour les labels
            self.label_total_articles.configure(text=f"Total articles: {len(articles)}")
            self.label_derniere_maj.configure(
                text=f"Dernière mise à jour: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"
            )
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement des stocks: {str(e)}")
        finally:
            cursor.close()
            conn.close()
    # --------------------------------------------------------------------------

    def setup_ui(self):
        """Configure l'interface utilisateur de la page de vente."""
    
        # --- Frame principale d'en-tête (Lot 1) ---
        header_frame = ctk.CTkFrame(self)
        header_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        header_frame.grid_columnconfigure((0, 1, 2, 3, 4, 5, 6, 7), weight=1)
    
        # Référence
        ctk.CTkLabel(header_frame, text="N° Facture:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.entry_ref_vente = ctk.CTkEntry(header_frame, width=150, font=ctk.CTkFont(size=16, weight="bold"))
        self.entry_ref_vente.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        self.entry_ref_vente.configure(state="readonly")
    
        # Date
        ctk.CTkLabel(header_frame, text="Date Sortie:").grid(row=0, column=2, padx=5, pady=5, sticky="w")
        self.entry_date_vente = ctk.CTkEntry(header_frame, width=150)
        self.entry_date_vente.grid(row=0, column=3, padx=5, pady=5, sticky="w")
        self.entry_date_vente.insert(0, datetime.now().strftime("%d/%m/%Y"))
    
        # Magasin
        ctk.CTkLabel(header_frame, text="Magasin de:").grid(row=0, column=4, padx=5, pady=5, sticky="w")
        self.combo_magasin = ctk.CTkComboBox(header_frame, width=200, values=["Chargement..."])
        self.combo_magasin.grid(row=0, column=5, padx=5, pady=5, sticky="w")
    
         # Client
        # Champ Entry pour client
        self.entry_client = ctk.CTkEntry(header_frame, width=200, placeholder_text="Client...")
        self.entry_client.grid(row=0, column=7, padx=5, pady=5, sticky="w")

        # Bouton loupe
        self.btn_search_client = ctk.CTkButton(
        header_frame,
        text="🔎",
        width=40,
        command=self.open_recherche_client
        )
        self.btn_search_client.grid(row=0, column=8, padx=2, pady=5, sticky="w")


        # NOUVEAU: Bouton Charger Proforma
        self.btn_charger_proforma = ctk.CTkButton(header_frame, text="📜 Proforma", 
                                    command=self.open_recherche_proforma, width=130,
                                    fg_color="#388e3c", hover_color="#2e7d32")
        self.btn_charger_proforma.grid(row=1, column=6, padx=5, pady=5, sticky="ew") # Col 6
        
        # Bouton Charger facture (Position ajustée)
        btn_charger_bs = ctk.CTkButton(header_frame, text="📂 Charger Facture", 
                                    command=self.ouvrir_recherche_sortie, width=130,
                                    fg_color="#1976d2", hover_color="#1565c0")
        btn_charger_bs.grid(row=1, column=7, padx=5, pady=5, sticky="ew") # Col 7 (Position d'origine)
    
        # Désignation (Colspan ajusté)
        ctk.CTkLabel(header_frame, text="Désignation:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.entry_designation = ctk.CTkEntry(header_frame, width=750)
        self.entry_designation.grid(row=1, column=1, columnspan=5, padx=5, pady=5, sticky="ew") # Colspan 5 (1 à 5)

        # --- Frame d'ajout de Détail (Lot 2) ---
        detail_frame = ctk.CTkFrame(self)
        detail_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="ew")
        detail_frame.grid_columnconfigure((0, 1, 2, 3, 4, 5, 6), weight=1)
        
        # Article
        ctk.CTkLabel(detail_frame, text="Article:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.entry_article = ctk.CTkEntry(detail_frame, width=300)
        self.entry_article.grid(row=1, column=0, padx=5, pady=5, sticky="ew")
        self.entry_article.configure(state="readonly")
        
        self.btn_recherche_article = ctk.CTkButton(detail_frame, text="🔎 Rechercher", command=self.open_recherche_article)
        self.btn_recherche_article.grid(row=1, column=1, padx=5, pady=5, sticky="w")
        
        # Quantité
        ctk.CTkLabel(detail_frame, text="Quantité Vente:").grid(row=0, column=2, padx=5, pady=5, sticky="w")
        self.entry_qtvente = ctk.CTkEntry(detail_frame, width=100)
        self.entry_qtvente.grid(row=1, column=2, padx=5, pady=5, sticky="ew")
        
        # Unité
        ctk.CTkLabel(detail_frame, text="Unité:").grid(row=0, column=3, padx=5, pady=5, sticky="w")
        self.entry_unite = ctk.CTkEntry(detail_frame, width=100)
        self.entry_unite.grid(row=1, column=3, padx=5, pady=5, sticky="ew")
        self.entry_unite.configure(state="readonly")

        # Remise (Nouveau champ)
        ctk.CTkLabel(detail_frame, text="Remise (%):").grid(row=0, column=4, padx=5, pady=5, sticky="w")
        self.entry_remise = ctk.CTkEntry(detail_frame, width=80)
        self.entry_remise.grid(row=1, column=4, padx=5, pady=5, sticky="ew")
        self.entry_remise.insert(0, "0") # Valeur par défaut
        self.entry_remise.configure(state="disabled") # Désactivé par défaut
        
        # Prix Unitaire (Décalé à la colonne 5)
        ctk.CTkLabel(detail_frame, text="Prix Unitaire:").grid(row=0, column=5, padx=5, pady=5, sticky="w")
        self.entry_prixunit = ctk.CTkEntry(detail_frame, width=100)
        self.entry_prixunit.configure(state="readonly")
        self.entry_prixunit.grid(row=1, column=5, padx=5, pady=5, sticky="ew")

        
        # Boutons d'action
        self.btn_ajouter = ctk.CTkButton(detail_frame, text="➕ Ajouter", command=self.valider_detail, 
                                        fg_color="#2e7d32", hover_color="#1b5e20")
        self.btn_ajouter.grid(row=2, column=7, padx=5, pady=5, sticky="w")
        
        # NOUVEAU: Bouton pour l'ajout en masse des détails du Proforma (Invisible initialement)
        self.btn_ajouter_proforma_bulk = ctk.CTkButton(detail_frame, text="✅ Ajouter Lignes Proforma", command=self.ajouter_details_proforma_en_masse, 
                                            fg_color="#00695c", hover_color="#004d40")

        self.btn_annuler_mod = ctk.CTkButton(detail_frame, text="✖️ Annuler Modif.", command=self.reset_detail_form, 
                                            fg_color="#d32f2f", hover_color="#b71c1c", state="disabled")
        self.btn_annuler_mod.grid(row=1, column=7, padx=5, pady=5, sticky="w")
        
        self.notif_stock_depot = ctk.CTkLabel(self, text="🔔", font=("Arial", 24), text_color="white")
        self.notif_stock_depot.place(x=850, y=10) # Placement au coin gauche

        # --- Ajout du bouton pour ouvrir la nouvelle page ---
        self.btn_suivi_depot = ctk.CTkButton(header_frame, text="🏪 Suivi Dépôt", 
                                     command=self.ouvrir_suivi_depot,
                                     fg_color="#607D8B", hover_color="#455A64")
        self.btn_suivi_depot.grid(row=0, column=9, padx=5, pady=5) # Ajustez la colonne selon votre grille

        # Lancer la vérification en arrière-plan
        self.verifier_alerte_stock_silencieuse()


        # --- Treeview pour les Détails (Lot 3) ---
        tree_frame = ctk.CTkFrame(self)
        tree_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="nsew")
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)
        
        style = ttk.Style()
        style.theme_use("clam") 
        style.configure("Treeview", rowheight=25, font=('Arial', 10), background=self._apply_appearance_mode(ctk.get_appearance_mode()))
        style.configure("Treeview.Heading", font=('Arial', 10, 'bold'))

        # Colonnes AJOUTÉES: "Montant"
        colonnes = ("ID_Article", "ID_Unite", "ID_Magasin", "Code Article", "Désignation", "Magasin", "Unité", "Remise (%)", "Prix Unitaire", "Quantité Vente", "Montant")
        self.tree_details = ttk.Treeview(tree_frame, columns=colonnes, show='headings')
        
        for col in colonnes:
            self.tree_details.heading(col, text=col.replace('_', ' ').title())
            if "ID" in col:
                 self.tree_details.column(col, width=0, stretch=False) 
            elif "Quantité" in col or "Prix" in col:
                 self.tree_details.column(col, width=100, anchor='e')
            elif "Montant" in col: 
                 self.tree_details.column(col, width=120, anchor='e')
            elif "Désignation" in col:
                 self.tree_details.column(col, width=350, anchor='w')
            else:
                 self.tree_details.column(col, width=150, anchor='w')
        
        # Scrollbar
        scrollbar = ctk.CTkScrollbar(tree_frame, command=self.tree_details.yview)
        self.tree_details.configure(yscrollcommand=scrollbar.set)
        
        self.tree_details.grid(row=0, column=0, sticky="nsew", padx=(5, 0), pady=5)
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 5), pady=5)
        
        # Bindings
        self.tree_details.bind('<Double-1>', self.modifier_detail)

        # --------------------------------------------------------------------------
        # --- NOUVEAU: Frame des Totaux (Lot 4) ---
        # --------------------------------------------------------------------------
        totals_frame = ctk.CTkFrame(self)
        totals_frame.grid(row=3, column=0, padx=10, pady=(0, 10), sticky="ew")
        totals_frame.grid_columnconfigure(0, weight=1) # Pour le total en lettres
        totals_frame.grid_columnconfigure(1, weight=0) # Pour le total général (à droite)

        # Total en Lettres (Côté gauche)
        ctk.CTkLabel(totals_frame, text="Total en Lettres:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=5, pady=5, sticky="nw")
        self.label_total_lettres = ctk.CTkLabel(totals_frame, text="Zéro Ariary", wraplength=700, justify="left", 
                                                font=ctk.CTkFont(slant="italic"))
        self.label_total_lettres.grid(row=1, column=0, padx=5, pady=5, sticky="ew")
        
        # Total Général (Côté droit)
        right_total_frame = ctk.CTkFrame(totals_frame, fg_color="transparent")
        right_total_frame.grid(row=0, column=1, rowspan=2, padx=5, pady=5, sticky="ne")
        
        ctk.CTkLabel(right_total_frame, text="TOTAL GÉNÉRAL:", font=ctk.CTkFont(size=14, weight="bold"), fg_color="transparent").pack(side="left", padx=5, pady=5)
        self.label_total_general = ctk.CTkLabel(right_total_frame, text=self.formater_nombre(0.0), 
                                               font=ctk.CTkFont(size=14, weight="bold"), text_color="#d32f2f")
        self.label_total_general.pack(side="right", padx=5, pady=5)
        # --------------------------------------------------------------------------

        # --- Frame de Boutons (Lot 5 - Anciennement Lot 4) ---
        btn_action_frame = ctk.CTkFrame(self)
        btn_action_frame.grid(row=4, column=0, padx=10, pady=10, sticky="ew")
        btn_action_frame.grid_columnconfigure((0, 1, 2), weight=1)
        
        self.btn_supprimer_ligne = ctk.CTkButton(btn_action_frame, text="🗑️ Supprimer Ligne", command=self.supprimer_detail, 
                                                 fg_color="#d32f2f", hover_color="#b71c1c")
        self.btn_supprimer_ligne.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        
        btn_nouveau_bs = ctk.CTkButton(btn_action_frame, text="📄 Nouvelle Facture", 
                               command=self.nouveau_facture, 
                               fg_color="#0288d1", hover_color="#01579b")
        btn_nouveau_bs.grid(row=0, column=0, padx=5, pady=5, sticky="w")
        
        self.btn_creer_avoir = ctk.CTkButton(
            self, 
            text="Créer Avoir", 
            command=self.tentative_ouverture_avoir, 
            fg_color="#e11d48"
        )

        # Ajustez row et column selon votre interface existante
        self.btn_creer_avoir.grid(row=10, column=0, pady=10, padx=10, sticky="ew")

        # Ajouter l'appel à la vérification des droits à la fin de setup_ui
        self.entry_remise.bind("<Button-1>", lambda e: self.verifier_droits_admin() if str(self.entry_remise.cget("state")) == "disabled" else None)
        
        btn_creer_proforma = ctk.CTkButton(btn_action_frame, text="📄 Créer Proforma", 
                               command=self._ouvrir_page_proforma, 
                               fg_color="#29CC00", hover_color="#00CC7A")
        btn_creer_proforma.grid(row=0, column=2, padx=5, pady=5, sticky="w")    

        self.btn_imprimer = ctk.CTkButton(btn_action_frame, text="🖨️ Imprimer Facture", command=self.open_impression_dialogue, 
                                          fg_color="#00695c", hover_color="#004d40", state="disabled")
        self.btn_imprimer.grid(row=0, column=3, padx=5, pady=5, sticky="ew") 
        
        self.btn_enregistrer = ctk.CTkButton(btn_action_frame, text="💾 Enregistrer la Facture", command=self.enregistrer_facture, 
                                             font=ctk.CTkFont(size=13, weight="bold"))
        self.btn_enregistrer.grid(row=0, column=4, padx=5, pady=5, sticky="e")

        # Initialisation des totaux
        self.calculer_totaux()
        
    def verifier_droits_admin(self):
        """Demande un code d'autorisation pour activer la Remise et l'Avoir."""
        # On commence par tout désactiver par sécurité
        self.btn_creer_avoir.configure(state="disabled")
        self.entry_remise.configure(state="disabled")

        # Ouvrir la boîte de dialogue pour demander le code
        dialog = PasswordDialog("Autorisation requise", "Veuillez saisir le code d'autorisation :")
        code_saisi = dialog.result

        if not code_saisi:
            return

        conn = self.connect_db()
        if not conn:
            return

        try:
            cursor = conn.cursor()
            # Vérification du code dans la colonne "code" de tb_codeautorisation
            cursor.execute("SELECT id FROM tb_codeautorisation WHERE code = %s", (code_saisi,))
            auth_data = cursor.fetchone()

            if auth_data:
                # Si le code est correct, on active les fonctionnalités
                self.btn_creer_avoir.configure(state="normal")
                self.entry_remise.configure(state="normal")
                messagebox.showinfo("Succès", "Accès accordé aux remises et avoirs.")
            else:
                messagebox.showerror("Erreur", "Code d'autorisation incorrect.")
                
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur de vérification : {str(e)}")
        finally:
            conn.close()
    
    def sort_tree(self, tree, col):
        """
        Trie les éléments du treeview selon la colonne `col`.
        - Pour 'Montant Total' : tri numérique
        - Pour 'Date' : tri par date au format JJ/MM/AAAA
        Cette fonction bascule l'ordre à chaque appel.
        """
        # Récupérer les enfants
        children = tree.get_children('')
        # Construire liste (valeur, item)
        vals = []
        for k in children:
            v = tree.set(k, col)
            vals.append((v, k))
        reverse = getattr(tree, "_sort_reverse_" + col, False)
        # Détection type
        try:
            if col == "Montant Total":
                def keyfn(x):
                    txt = x[0] or "0"
                    txt = txt.replace(" ", "").replace(".", "").replace(",", ".")
                    return float(txt) if txt not in ("", None) else 0.0
            elif col == "Date":
                from datetime import datetime as _dt
                def keyfn(x):
                    txt = x[0] or ""
                    try:
                        return _dt.strptime(txt, "%d/%m/%Y")
                    except:
                        return _dt.min
            else:
                def keyfn(x):
                    return x[0] or ""
            vals.sort(key=keyfn, reverse=reverse)
        except Exception:
            # fallback to string sort
            vals.sort(reverse=reverse)
        # reposition
        for index, (_, item) in enumerate(vals):
            tree.move(item, '', index)
        # toggle reverse flag
        setattr(tree, "_sort_reverse_" + col, not reverse)

    def open_recherche_client(self):
        fen = ctk.CTkToplevel(self)
        fen.title("Rechercher un client")
        fen.geometry("500x400")
        fen.grab_set()

        frame = ctk.CTkFrame(fen)
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        ctk.CTkLabel(frame, text="Rechercher un client :", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=5)
        entry_search = ctk.CTkEntry(frame, placeholder_text="Nom client...")
        entry_search.pack(fill="x", padx=5, pady=5)

        # Treeview
        colonnes = ("ID", "Nom Client")
        tree = ttk.Treeview(frame, columns=colonnes, show="headings", height=10)
        
        tree.heading("ID", text="ID")
        tree.heading("Nom Client", text="Nom Client")
        tree.column("ID", width=0, stretch=False)
        tree.column("Nom Client", width=300, anchor="w")
        tree.pack(fill="both", expand=True, pady=5)

        # Fonction chargement
        def charger_clients(filtre=""):
            for item in tree.get_children():
                tree.delete(item)

            conn = self.connect_db()
            if not conn: return
            try:
                cursor = conn.cursor()
                filtre_like = f"%{filtre}%"
                cursor.execute("""
                    SELECT idclient, nomcli FROM tb_client 
                    WHERE deleted = 0 AND nomcli ILIKE %s
                    ORDER BY nomcli
                """, (filtre_like,))
                clients = cursor.fetchall()
                for id_client, nom_client in clients:
                    tree.insert("", "end", values=(id_client, nom_client))
            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur lors du chargement des clients: {str(e)}")
            finally:
                conn.close()

        def rechercher(*args):
            charger_clients(entry_search.get())

        entry_search.bind('<KeyRelease>', rechercher)

        def valider_selection():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("Attention", "Veuillez sélectionner un client")
                return

            values = tree.item(selection[0])['values']
            id_client = values[0]
            nom_client = values[1]
            
            # Mise à jour de l'Entry Client
            self.entry_client.delete(0, "end")
            self.entry_client.insert(0, nom_client)

            # Mise à jour de la map (si le client était nouveau, il a déjà été ajouté dans enregistrer_facture)
            self.client_map[nom_client] = id_client

            fen.destroy()

        tree.bind('<Double-Button-1>', lambda e: valider_selection())

        # Boutons
        btn_frame = ctk.CTkFrame(frame)
        btn_frame.pack(fill="x", pady=5)
        btn_annuler = ctk.CTkButton(btn_frame, text="❌ Annuler", command=fen.destroy, fg_color="#d32f2f", hover_color="#b71c1c")
        btn_annuler.pack(side="left", padx=5, pady=5)
        btn_valider = ctk.CTkButton(btn_frame, text="✅ Valider", command=valider_selection, fg_color="#2e7d32", hover_color="#1b5e20")
        btn_valider.pack(side="right", padx=5, pady=5)

        charger_clients()

    def generer_reference(self):
        """Génère la référence de la facture (ex: 2023-FA-00001)."""
        if self.mode_modification and self.idvente_charge:
            return # Ne pas régénérer la référence en mode modification
            
        conn = self.connect_db()
        if not conn: return
        
        try:
            cursor = conn.cursor()
            annee = datetime.now().year
            
            # Trouver la dernière référence de l'année
            cursor.execute("""
                SELECT refvente FROM tb_vente 
                WHERE refvente ILIKE %s 
                ORDER BY id DESC 
                LIMIT 1
            """, (f"%{annee}-FA-%",))
            
            derniere_ref = cursor.fetchone()
            nouveau_numero = 1
            
            if derniere_ref:
                parts = derniere_ref[0].split('-')
                if len(parts) == 3 and parts[1] == 'FA':
                    try:
                        partie_num = parts[-1]
                        nouveau_numero = int(partie_num) + 1
                    except ValueError:
                        nouveau_numero = 1
            
            nouvelle_ref = f"{annee}-FA-{nouveau_numero:05d}"
            
            self.entry_ref_vente.configure(state="normal")
            self.entry_ref_vente.delete(0, "end")
            self.entry_ref_vente.insert(0, nouvelle_ref)
            self.entry_ref_vente.configure(state="readonly")

        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de la génération de la référence: {str(e)}")
        finally:
            conn.close()

    def charger_magasins(self):
        """Charge les magasins pour le combobox."""
        conn = self.connect_db()
        if not conn: return
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT idmag, designationmag FROM tb_magasin WHERE deleted = 0 ORDER BY designationmag")
            magasins = cursor.fetchall()
            self.magasin_map = {nom: id_ for id_, nom in magasins}
            self.magasin_ids = [id_ for id_, nom in magasins]
            noms_magasins = list(self.magasin_map.keys())
        
            # 🔥 INITIALISER LE COMBOBOX DE LIGNE
            self.combo_magasin.configure(values=noms_magasins)
            if noms_magasins:
                self.combo_magasin.set(noms_magasins[0])
            else:
                self.combo_magasin.set("Aucun magasin trouvé")
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement des magasins: {str(e)}")
        finally:
            conn.close()

    def charger_client(self):
        """Charge uniquement la map des clients pour la recherche"""
        conn = self.connect_db()
        if not conn: return
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT idclient, nomcli FROM tb_client WHERE deleted = 0 ORDER BY nomcli")
            clients = cursor.fetchall()
            self.client_map = {nom: id_ for id_, nom in clients}
            self.client_ids = [id_ for id_, nom in clients]
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement des clients: {str(e)}")
        finally:
            conn.close()

    def charger_infos_societe(self):
        """Charge les informations de la société pour l'impression."""
        conn = self.connect_db()
        if not conn: 
            self.infos_societe = {}  # ✅ Initialiser avec un dict vide
            return
    
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT nomsociete, adressesociete, villesociete, contactsociete, nifsociete, statsociete, cifsociete, ambleme, autre FROM tb_infosociete LIMIT 1")
            info = cursor.fetchone()
            if info:
                self.infos_societe = {
                'nomsociete': info[0],
                'adressesociete': info[1],
                'villesociete': info[2],
                'contactsociete': info[3],
                'nifsociete': info[4],
                'statsociete': info[5],
                'cifsociete': info[6],
                'ambleme': info[7],
                'autre': info[8]
            }
            else:
                # ✅ Si aucune info trouvée, initialiser avec des valeurs par défaut
                self.infos_societe = {
                'nomsociete': 'NOM SOCIÉTÉ',
                'adressesociete': 'N/A',
                'villesociete': 'N/A',
                'contactsociete': 'N/A',
                'nifsociete': 'N/A',
                'statsociete': 'N/A',
                'cifsociete': 'N/A',
                'ambleme': '',
                'autre': ''
            }
        except Exception as e:
            messagebox.showwarning("Avertissement", f"Impossible de charger les infos société pour l'impression: {str(e)}")
            # ✅ En cas d'erreur, initialiser avec des valeurs par défaut
            self.infos_societe = {
            'nomsociete': 'NOM SOCIÉTÉ',
            'adressesociete': 'N/A',
            'villesociete': 'N/A',
            'contactsociete': 'N/A',
            'nifsociete': 'N/A',
            'statsociete': 'N/A',
            'cifsociete': 'N/A',
            'ambleme': '',
            'autre': ''
            }
        finally:
            cursor.close()
            conn.close()

    def open_recherche_article(self):
        """Ouvre une fenêtre pour rechercher et sélectionner un article."""
        if self.index_ligne_selectionnee is not None:
            messagebox.showwarning("Attention", "Veuillez d'abord valider ou annuler la modification de la ligne en cours")
            return

        fenetre_recherche = ctk.CTkToplevel(self)
        fenetre_recherche.title("Rechercher un article pour la sortie")
        fenetre_recherche.geometry("1000x600")
        fenetre_recherche.grab_set()

        main_frame = ctk.CTkFrame(fenetre_recherche)
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)

        titre = ctk.CTkLabel(main_frame, text="Sélectionner un article", font=ctk.CTkFont(size=16, weight="bold"))
        titre.pack(pady=(0, 10))

        # Zone de recherche
        search_frame = ctk.CTkFrame(main_frame)
        search_frame.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(search_frame, text="🔍 Rechercher:").pack(side="left", padx=5)
        entry_search = ctk.CTkEntry(search_frame, placeholder_text="Code ou désignation...", width=300)
        entry_search.pack(side="left", padx=5, fill="x", expand=True)

        # Treeview
        tree_frame = ctk.CTkFrame(main_frame)
        tree_frame.pack(fill="both", expand=True, pady=(0, 10))

        colonnes = ("ID_Article", "ID_Unite", "Code", "Désignation", "Unité", "Prix Unitaire", "Stock")
        tree = ttk.Treeview(tree_frame, columns=colonnes, show='headings', height=15)
    
        style = ttk.Style()
        style.configure("Treeview", rowheight=25, font=('Arial', 10)) 
        style.configure("Treeview.Heading", font=('Arial', 10, 'bold'))

        tree.heading("ID_Article", text="ID_Article")
        tree.heading("ID_Unite", text="ID_Unite")
        tree.heading("Code", text="Code")
        tree.heading("Désignation", text="Désignation")
        tree.heading("Prix Unitaire", text="Prix Unitaire")
        tree.heading("Unité", text="Unité")
        tree.heading("Stock", text="Stock Actuel (Total)")
    
        tree.column("ID_Article", width=0, stretch=False)
        tree.column("ID_Unite", width=0, stretch=False)
        tree.column("Code", width=150, anchor='w')
        tree.column("Désignation", width=350, anchor='w')
        tree.column("Prix Unitaire", width=100, anchor='e')
        tree.column("Unité", width=100, anchor='w')
        tree.column("Stock", width=120, anchor='e')

        scrollbar = ctk.CTkScrollbar(tree_frame, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
    
        # Fonction de chargement
        def charger_articles(filtre=""):
            for item in tree.get_children():
                tree.delete(item)

            conn = self.connect_db()
            if not conn: return
            try:
                cursor = conn.cursor()
                filtre_like = f"%{filtre}%"
            
                # Requête SQL corrigée - Ordre des colonnes
                query = """
                SELECT DISTINCT 
                    a.idarticle, 
                    u.idunite,
                    u.codearticle, 
                    a.designation, 
                    u.designationunite,
                    COALESCE(p.prix, 0) as prix
                FROM tb_article a
                INNER JOIN tb_unite u ON a.idarticle = u.idarticle
                LEFT JOIN tb_prix p ON a.idarticle = p.idarticle AND u.idunite = p.idunite
                WHERE a.deleted = 0
                AND (u.codearticle ILIKE %s OR a.designation ILIKE %s)
                ORDER BY u.codearticle, a.designation
                """
                cursor.execute(query, (filtre_like, filtre_like))
                articles = cursor.fetchall()

                # CORRECTION: Extraction correcte des 6 colonnes
                for row in articles:
                    id_art = row[0]      # idarticle
                    id_unite = row[1]    # idunite
                    code_art = row[2]    # codearticle
                    nom_art = row[3]     # designation
                    nom_unite = row[4]   # designationunite
                    prix_db = row[5]     # prix
                
                    # Calcul du stock total (tous magasins confondus)
                    stock = self.calculer_stock_article(id_art, id_unite, idmag=None)
                
                    # Récupération du prix
                    prix_unit = prix_db if prix_db and prix_db > 0 else self.get_article_price(id_art, id_unite)
                
                    # Insertion dans le Treeview
                    tree.insert('', 'end', values=(
                        id_art, 
                        id_unite, 
                        code_art or "", 
                        nom_art or "", 
                        nom_unite or "", 
                        self.formater_nombre(prix_unit),
                        self.formater_nombre(stock)
                    ))

            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur lors du chargement des articles: {str(e)}")
                import traceback
                traceback.print_exc()
            finally:
                if 'cursor' in locals() and cursor:
                    cursor.close()
                if conn:
                    conn.close()

        def rechercher(*args):
            charger_articles(entry_search.get())

        entry_search.bind('<KeyRelease>', rechercher)

        def valider_selection():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("Attention", "Veuillez sélectionner un article")
                return

            values = tree.item(selection[0])['values']
            stock_texte = values[6]
            stock_reel = self.parser_nombre(stock_texte)

            if stock_reel <= 0:
                if not messagebox.askyesno("Stock faible", f"Le stock disponible ({stock_texte} {values[4]}) est nul ou négatif. Voulez-vous continuer la sortie?"):
                    return
        
            article_data = {
                'idarticle': values[0],
                'nom_article': values[3],
                'idunite': values[1],
                'nom_unite': values[4],
                'code_article': values[2]
            }
            # Utilise le prix unitaire affiché dans la liste
            last_price = self.parser_nombre(values[5])
            article_data['prixunit'] = last_price
        
            fenetre_recherche.destroy()
            self.on_article_selected(article_data)

        tree.bind('<Double-Button-1>', lambda e: valider_selection())

        # Boutons
        btn_frame = ctk.CTkFrame(main_frame)
        btn_frame.pack(fill="x")
        btn_annuler = ctk.CTkButton(btn_frame, text="❌ Annuler", command=fenetre_recherche.destroy, fg_color="#d32f2f", hover_color="#b71c1c")
        btn_annuler.pack(side="left", padx=5, pady=5)
        btn_valider = ctk.CTkButton(btn_frame, text="✅ Valider", command=valider_selection, fg_color="#2e7d32", hover_color="#1b5e20")
        btn_valider.pack(side="right", padx=5, pady=5)

        # Chargement initial
        charger_articles()
        
             
        

    # --- GESTION DU DÉTAIL DE SORTIE (MÉTHODES CORRIGÉES) ---

    def on_article_selected(self, article_data):
        """Met à jour les champs après sélection d'un article."""
        self.article_selectionne = article_data

        # Affichage Article
        designation_complete = f"[{article_data.get('code_article', 'N/A')}] {article_data['nom_article']}"
        self.entry_article.configure(state="normal")
        self.entry_article.delete(0, "end")
        self.entry_article.insert(0, designation_complete)
        self.entry_article.configure(state="readonly")

        # Affichage unité
        self.entry_unite.configure(state="normal")
        self.entry_unite.delete(0, "end")
        self.entry_unite.insert(0, article_data['nom_unite'])
        self.entry_unite.configure(state="readonly")
    
        # --- Récupération prix unitaire automatique ---
        prix = article_data.get("prixunit", 0.0)
        prix_format = self.formater_nombre(prix)
        self.entry_prixunit.configure(state="normal")
        self.entry_prixunit.delete(0, "end")
        self.entry_prixunit.insert(0, prix_format)
        self.entry_prixunit.configure(state="readonly")
    
        # Reset quantité et focus
        self.entry_qtvente.delete(0, "end")
        self.entry_qtvente.insert(0, "1,00")
        self.entry_qtvente.focus_set()

        # ✅ NOUVEAU : Appeler le callback pour afficher le stock par dépôt
        if hasattr(self, 'on_article_selected_callback') and self.on_article_selected_callback:
            try:
                self.on_article_selected_callback(
                    article_data['idarticle'],
                    article_data['idunite'],
                    article_data.get('code_article', ''),
                    article_data['nom_article'],
                    article_data['nom_unite'],
                    check_only=False
                )
            except Exception as e:
                print(f"Erreur callback stock: {e}")

    def format_detail_for_treeview(self, detail):
        """Formate le dictionnaire de détail en tuple pour l'affichage dans le Treeview."""
        remise = float(detail.get('remise', 0))  # ✅ Conversion en float
        qtvente = float(detail['qtvente'])  # ✅ Conversion en float
        prixunit = float(detail['prixunit'])  # ✅ Conversion en float
    
        montant_ht = qtvente * prixunit
        montant_remise = montant_ht * (remise / 100)
        montant_ttc = montant_ht - montant_remise

        return (
            detail['idarticle'],
            detail['idunite'],
            detail['idmag'],
            detail.get('code_article', 'N/A'),
            detail['nom_article'],
            detail['designationmag'],
            detail['nom_unite'],
            self.formater_nombre(remise),
            self.formater_nombre(prixunit),
            self.formater_nombre(qtvente),
            self.formater_nombre(montant_ht),
            self.formater_nombre(montant_ttc)
        )
    def charger_details_treeview(self):
        """Charge ou recharge les détails de vente dans le Treeview."""
        for item in self.tree_details.get_children():
            self.tree_details.delete(item)

        for detail in self.detail_vente:
            self.tree_details.insert('', 'end', values=self.format_detail_for_treeview(detail))
            
        self.calculer_totaux() # Recalculer le total après chargement

    def calculer_totaux(self):
        """Calcule et affiche le total général et le total en lettres."""
        total_general = 0
        for d in self.detail_vente:
            remise = float(d.get('remise', 0))  # ✅ Conversion en float
            montant_ht = float(d['qtvente']) * float(d['prixunit'])  # ✅ Conversion en float
            montant_ttc = montant_ht * (1 - remise / 100)
            total_general += montant_ttc

        # Affichage du total général
        total_format = self.formater_nombre(total_general)
        self.label_total_general.configure(text=total_format)

        # Affichage du total en lettres
        total_lettres = nombre_en_lettres_fr(total_general)
        self.label_total_lettres.configure(text=total_lettres)

    def valider_detail(self):
        """Ajoute un article à la liste des détails de vente."""
        if not self.article_selectionne:
            messagebox.showwarning("Attention", "Veuillez d'abord sélectionner un article.")
            return

        magasin_selectionne_nom = self.combo_magasin.get()
        idmag = self.magasin_map.get(magasin_selectionne_nom)

        if not idmag:
            messagebox.showerror("Erreur", "Veuillez sélectionner un Magasin valide.")
            return
    
        try:
            qtvente = self.parser_nombre(self.entry_qtvente.get())
            prixunit = self.parser_nombre(self.entry_prixunit.get())
            remise = float(self.entry_remise.get() or 0)  # ✅ Récupération de la remise
        except ValueError:
            messagebox.showerror("Erreur", "Veuillez entrer une quantité, un prix unitaire et une remise valides.")
            return

        if qtvente <= 0 or prixunit <= 0:
            messagebox.showwarning("Attention", "La quantité vendue et le prix unitaire doivent être positifs.")
            return
    
        if remise < 0 or remise > 100:
            messagebox.showwarning("Attention", "La remise doit être entre 0 et 100%.")
            return

        # Vérification du stock
        if self.index_ligne_selectionnee is None: 
            stock_disponible = self.calculer_stock_article(
                self.article_selectionne['idarticle'], 
                self.article_selectionne['idunite'], 
                idmag
            )
    
            if qtvente > stock_disponible:
                if not messagebox.askyesno("Stock Insuffisant", 
                                  f"Stock disponible ({self.formater_nombre(stock_disponible)} {self.article_selectionne['nom_unite']}) est inférieur à la quantité demandée. Continuer?"):
                    return

        # ✅ Ajout de la remise dans le dictionnaire
        nouveau_detail = {
            'idarticle': self.article_selectionne['idarticle'],
            'nom_article': self.article_selectionne['nom_article'],
            'idunite': self.article_selectionne['idunite'],
            'nom_unite': self.article_selectionne['nom_unite'],
            'code_article': self.article_selectionne['code_article'],
            'qtvente': qtvente,
            'prixunit': prixunit,
            'remise': remise,  # ✅ AJOUT
            'designationmag': magasin_selectionne_nom,
            'idmag': idmag 
        }

        if self.index_ligne_selectionnee is not None:
            self.detail_vente[self.index_ligne_selectionnee] = nouveau_detail
            self.index_ligne_selectionnee = None
        else:
            self.detail_vente.append(nouveau_detail)

       
        self.reset_detail_form()
        self.charger_details_treeview()

        

    def modifier_detail(self, event):
        """Charge les données d'un détail sélectionné pour modification."""
        selected_item = self.tree_details.focus()
        if not selected_item:
            return

        try:
            self.index_ligne_selectionnee = self.tree_details.index(selected_item)
            detail = self.detail_vente[self.index_ligne_selectionnee]
        except IndexError:
            messagebox.showerror("Erreur", "Erreur lors de la récupération de la ligne.")
            self.reset_detail_form()
            return

        self.article_selectionne = {
            'idarticle': detail['idarticle'],
            'nom_article': detail['nom_article'],
            'idunite': detail['idunite'],
            'nom_unite': detail['nom_unite'],
            'code_article': detail.get('code_article', 'N/A')
        }

        designation_complete = f"[{detail.get('code_article', 'N/A')}] {detail['nom_article']}"
        self.entry_article.configure(state="normal")
        self.entry_article.delete(0, "end")
        self.entry_article.insert(0, designation_complete)
        self.entry_article.configure(state="readonly")

        self.entry_unite.configure(state="normal")
        self.entry_unite.delete(0, "end")
        self.entry_unite.insert(0, detail['nom_unite'])
        self.entry_unite.configure(state="readonly")

        self.entry_remise.delete(0, "end")
        self.entry_remise.insert(0, str(detail.get('remise', 0)))

        self.entry_qtvente.delete(0, "end")
        self.entry_qtvente.insert(0, self.formater_nombre(detail['qtvente']))

        self.entry_prixunit.configure(state="normal")
        self.entry_prixunit.delete(0, "end")
        self.entry_prixunit.insert(0, self.formater_nombre(detail['prixunit']))
        self.entry_prixunit.configure(state="readonly")
        
        # Mettre à jour le combo magasin (optionnel, on suppose qu'on ne change pas le magasin en cours de modif de ligne)
        self.combo_magasin.set(detail['designationmag'])

        # Mise à jour des boutons
        self.btn_ajouter.configure(text="✔️ Valider Modif.", fg_color="#0288d1", hover_color="#01579b")
        self.btn_annuler_mod.configure(state="normal")
        self.btn_recherche_article.configure(state="disabled")

    def reset_detail_form(self):
        """Réinitialise les champs de saisie de détail."""
        self.article_selectionne = None
        self.index_ligne_selectionnee = None
        
        self.entry_article.configure(state="normal")
        self.entry_article.delete(0, "end")
        self.entry_article.configure(state="readonly")
        
        self.entry_qtvente.delete(0, "end")
        self.entry_prixunit.configure(state="normal")
        self.entry_prixunit.delete(0, "end")
        self.entry_prixunit.configure(state="readonly")
        
        self.entry_unite.configure(state="normal")
        self.entry_unite.delete(0, "end")
        self.entry_unite.configure(state="readonly")
        
        self.btn_ajouter.configure(text="➕ Ajouter", fg_color="#2e7d32", hover_color="#1b5e20")
        self.btn_annuler_mod.configure(state="disabled")
        self.btn_recherche_article.configure(state="normal")

        # Assurer que l'entrée manuelle est active si l'état Proforma est vide
        if not self.details_proforma_a_ajouter:
            self.activer_entree_manuelle()


    def supprimer_detail(self):
        """Supprime la ligne de détail sélectionnée."""
        selected_item = self.tree_details.focus()
        if not selected_item:
            messagebox.showwarning("Attention", "Veuillez sélectionner une ligne à supprimer.")
            return

        if messagebox.askyesno("Confirmation", "Êtes-vous sûr de vouloir supprimer cette ligne de détail?"):
            index = self.tree_details.index(selected_item)
            try:
                self.detail_vente.pop(index)
                self.reset_detail_form()
                self.charger_details_treeview()
            except IndexError:
                messagebox.showerror("Erreur", "Erreur lors de la suppression de la ligne.")

    def ouvrir_recherche_sortie(self):
        """Ouvre une fenêtre pour rechercher une vente existante à charger."""
        if self.mode_modification:
            messagebox.showwarning("Attention", "Veuillez d'abord terminer la modification de la facture actuelle.")
            return

        fenetre = ctk.CTkToplevel(self)
        fenetre.title("Charger une Facture pour Modification")
        fenetre.geometry("1000x500")
        fenetre.grab_set()

        main_frame = ctk.CTkFrame(fenetre)
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Zone de recherche
        search_frame = ctk.CTkFrame(main_frame)
        search_frame.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(search_frame, text="🔍 Rechercher N° Facture ou Client:").pack(side="left", padx=5)
        entry_search = ctk.CTkEntry(search_frame, placeholder_text="Référence ou Nom client...", width=300)
        entry_search.pack(side="left", padx=5, fill="x", expand=True)
        
        # Treeview
        tree_frame = ctk.CTkFrame(main_frame)
        tree_frame.pack(fill="both", expand=True, pady=(0, 10))
        
        colonnes = ("ID", "Ref Vente", "Date", "Description", "Montant Total", "Utilisateur", "Nb Lignes")
        tree = ttk.Treeview(tree_frame, columns=colonnes, show='headings', height=15)
        
        style = ttk.Style()
        style.configure("Treeview", rowheight=25, font=('Arial', 10)) 
        style.configure("Treeview.Heading", font=('Arial', 10, 'bold'))

        tree.heading("ID", text="ID")
        tree.heading("Ref Vente", text="N° Facture")
        tree.heading("Date", text="Date", command=lambda: self.sort_tree(tree, "Date"))
        tree.heading("Description", text="Description")
        tree.heading("Montant Total", text="Montant Total", command=lambda: self.sort_tree(tree, "Montant Total"))
        tree.heading("Utilisateur", text="Utilisateur")
        tree.heading("Nb Lignes", text="Qté Lignes")
        
        tree.column("ID", width=0, stretch=False)
        tree.column("Ref Vente", width=120, anchor='w')
        tree.column("Date", width=100, anchor='center')
        tree.column("Description", width=250, anchor='w')
        tree.column("Montant Total", width=120, anchor='e')
        tree.column("Utilisateur", width=150, anchor='w')
        tree.column("Nb Lignes", width=80, anchor='center')

        scrollbar = ctk.CTkScrollbar(tree_frame, command=tree.yview)
        tree.tag_configure("impaye", foreground="red")
        tree.tag_configure("paye", foreground="black")
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        var_filtre_impaye = ctk.BooleanVar(value=False)
        chk_impaye = ctk.CTkCheckBox(search_frame, text="Afficher seulement impayées", variable=var_filtre_impaye)
        chk_impaye.pack(side='right', padx=5)

        def _on_filtre_change(*args):
            charger_vente(entry_search.get())
        
        try:
            var_filtre_impaye.trace_add('write', _on_filtre_change)
        except Exception:
            try:
                var_filtre_impaye.trace('w', _on_filtre_change)
            except Exception:
                pass

        def charger_vente(filtre=""):
            conn = self.connect_db()
            if not conn: return
            try:
                cursor = conn.cursor()
                
                filtre_impaye = var_filtre_impaye.get()
                
                # Début de la requête SQL
                sql = """
                    SELECT 
                        v.id, v.refvente, v.dateregistre, v.description, c.nomcli, 
                        (u.nomuser || ' ' || u.prenomuser) as utilisateur,
                        COALESCE(SUM(vd.qtvente * vd.prixunit), 0) as total_montant,
                        COUNT(vd.id) as nb_lignes
                    FROM 
                        tb_vente v
                    LEFT JOIN 
                        tb_client c ON v.idclient = c.idclient
                    INNER JOIN 
                        tb_users u ON v.iduser = u.iduser
                    LEFT JOIN
                        tb_ventedetail vd ON v.id = vd.idvente
                    WHERE 
                        v.deleted = 0 
                        AND (v.refvente ILIKE %s OR c.nomcli ILIKE %s)
                """
                
                # Ajout du filtre impayé
                # Note: La logique de paiement n'est pas détaillée ici, mais on assume un champ 'paye' ou une table 'paiement'
                # Pour cet exemple, je vais simplifier en supposant qu'une facture n'est jamais impayée dans tb_vente (pas de gestion de caisse)
                # Si vous avez une table de paiement, vous devriez ajuster cette clause WHERE
                # Pour l'instant, le filtre impayé est désactivé / à implémenter si la table 'paiement' est disponible.

                sql += """
                    GROUP BY
                        v.id, v.refvente, v.dateregistre, v.description, c.nomcli, utilisateur
                    ORDER BY 
                        v.dateregistre DESC
                """
                
                filtre_like = f"%{filtre}%"
                cursor.execute(sql, (filtre_like, filtre_like))
                ventes = cursor.fetchall()

                # Clear existing items
                for item in tree.get_children():
                    tree.delete(item)
                    
                for vente in ventes:
                    idvente, refvente, dateregistre, description, nomcli, utilisateur, total_montant, nb_lignes = vente
                    
                    date_str = dateregistre.strftime("%d/%m/%Y")
                    montant_str = self.formater_nombre(total_montant)
                    
                    tag = "paye" # À ajuster avec la vraie logique de paiement

                    tree.insert('', 'end', values=(
                        idvente, 
                        refvente, 
                        date_str, 
                        f"{description} ({nomcli or 'Client Divers'})", 
                        montant_str, 
                        utilisateur, 
                        nb_lignes
                    ), tags=(tag,))

            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur lors du chargement: {str(e)}")
            finally:
                if 'cursor' in locals() and cursor: cursor.close()
                if conn: conn.close()

            tree.tag_configure("impaye", foreground="red")
            tree.tag_configure("paye", foreground="black")

        def rechercher(*args):
            charger_vente(entry_search.get())

        entry_search.bind('<KeyRelease>', rechercher)

        def valider_selection():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("Attention", "Veuillez sélectionner un bon de sortie")
                return

            values = tree.item(selection[0])['values']
            idvente = values[0]
            fenetre.destroy()
            self.charger_vente_modification(idvente)

        tree.bind('<Double-Button-1>', lambda e: valider_selection())

        # Boutons
        btn_frame = ctk.CTkFrame(main_frame)
        btn_frame.pack(fill="x")
        btn_annuler = ctk.CTkButton(btn_frame, text="❌ Annuler", command=fenetre.destroy, fg_color="#d32f2f", hover_color="#b71c1c")
        btn_annuler.pack(side="left", padx=5, pady=5)
        btn_valider = ctk.CTkButton(btn_frame, text="✅ Charger", command=valider_selection, fg_color="#2e7d32", hover_color="#1b5e20")
        btn_valider.pack(side="right", padx=5, pady=5)
        
        charger_vente()


    def charger_vente_modification(self, idvente: int):
        """Charge une vente existante pour modification/consultation."""
        self.nouveau_facture() # Reset complet de l'interface
    
        conn = self.connect_db()
        if not conn: return

        try:
            cursor = conn.cursor()

            # 1. Charger l'en-tête
            sql_vente = """
                SELECT v.id, v.refvente, v.dateregistre, v.description, c.nomcli, v.idclient
                FROM tb_vente v 
                LEFT JOIN tb_client c ON v.idclient = c.idclient 
                WHERE v.id = %s
            """
            cursor.execute(sql_vente, (idvente,))
            vente_row = cursor.fetchone()

            if not vente_row:
                messagebox.showerror("Erreur", "Facture introuvable.")
                return

            # ✅ Décomposer correctement les colonnes
            id_vente_db, refvente, dateregistre, description, nomcli, idclient = vente_row

            # 2. Charger les détails
            sql_details = """
                SELECT 
                    vd.idmag, m.designationmag, vd.idarticle, u.codearticle, a.designation,
                    vd.idunite, u.designationunite, vd.qtvente, vd.prixunit, COALESCE(vd.remise, 0) as remise
                FROM tb_ventedetail vd 
                INNER JOIN tb_article a ON vd.idarticle = a.idarticle 
                INNER JOIN tb_unite u ON vd.idunite = u.idunite
                INNER JOIN tb_magasin m ON vd.idmag = m.idmag
                WHERE vd.idvente = %s
            """
            cursor.execute(sql_details, (idvente,))
            details = cursor.fetchall()
        
            # 3. Mettre à jour l'interface
            self.idvente_charge = idvente
            self.mode_modification = True
        
            self.entry_ref_vente.configure(state="normal")
            self.entry_ref_vente.delete(0, "end")
            self.entry_ref_vente.insert(0, refvente)
            self.entry_ref_vente.configure(state="readonly")
        
            self.entry_date_vente.delete(0, "end")
            self.entry_date_vente.insert(0, dateregistre.strftime("%d/%m/%Y"))
        
            self.entry_designation.delete(0, "end")
            self.entry_designation.insert(0, description or "")
        
            self.entry_client.delete(0, "end")
            self.entry_client.insert(0, nomcli or "Client Divers")
            if nomcli:
                self.client_map[nomcli] = idclient

            self.detail_vente = []
            for row in details:
                idmag_d, designationmag, idarticle, codearticle, designation_art, idunite, designationunite, qtvente, prixunit, remise = row
                self.detail_vente.append({
                    'idmag': idmag_d,
                    'designationmag': designationmag,
                    'idarticle': idarticle,
                    'code_article': codearticle,
                    'nom_article': designation_art,
                    'idunite': idunite,
                    'nom_unite': designationunite,
                    'qtvente': float(qtvente),      # ✅ Conversion en float
                    'prixunit': float(prixunit),    # ✅ Conversion en float
                    'remise': float(remise)         # ✅ Conversion en float
                })

            self.charger_details_treeview()

            # Mettre à jour les boutons
            self.btn_enregistrer.configure(text="🔄 Modifier la Facture", fg_color="#ff9800", hover_color="#f57c00", state="normal")
            self.btn_imprimer.configure(state="normal")
            self.btn_charger_proforma.configure(state="disabled")

            messagebox.showinfo("Chargement Réussi", f"La Facture N° {refvente} a été chargée pour modification.")

        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement de la facture: {str(e)}")
            import traceback
            traceback.print_exc()
            self.nouveau_facture()
        finally:
            if 'cursor' in locals() and cursor: 
                cursor.close()
            if conn: 
                conn.close()

    def nouveau_facture(self):
        """Réinitialise le formulaire pour une nouvelle facture/bon de sortie."""
        self.generer_reference()
        self.entry_date_vente.delete(0, "end")
        self.entry_date_vente.insert(0, datetime.now().strftime("%d/%m/%Y"))
        self.entry_designation.delete(0, "end")
        self.entry_client.delete(0, "end")
        self.detail_vente = []
        self.charger_details_treeview() # Recharge le treeview vide
        self.idvente_charge = None
        self.mode_modification = False
        self.btn_enregistrer.configure(state="normal", text="💾 Enregistrer la Facture", fg_color="#2196f3", hover_color="#1976d2")
        self.btn_imprimer.configure(state="disabled")
        self.btn_charger_proforma.configure(state="normal") # Réactiver le bouton Proforma
        
        # Assurer que l'état Proforma est réinitialisé
        self.reset_proforma_state()


    def enregistrer_facture(self):
        """Sauvegarde les factures (une par magasin) dans la base de données."""
    
        # Protection contre le double-clic
        if hasattr(self, '_enregistrement_en_cours') and self._enregistrement_en_cours:
            print("⚠️ Enregistrement déjà en cours, ignoré")
            return
    
        self._enregistrement_en_cours = True
        self.btn_enregistrer.configure(state="disabled")
    
        try:
            if not self.detail_vente:
                messagebox.showwarning("Attention", "Veuillez ajouter des articles avant d'enregistrer.")
                return
        
            if self.id_user_connecte is None:
                messagebox.showerror("Erreur Critique", 
                                   "Aucun utilisateur connecté. Impossible d'enregistrer la facture.\n"
                                   "Veuillez vous reconnecter.")
                return
        
            # --- RÉCUPÉRATION DES INFOS ---
            date_vente_str = self.entry_date_vente.get()
            description = self.entry_designation.get().strip()
            client_nom = self.entry_client.get().strip()
        
            if client_nom == "":
                messagebox.showerror("Erreur", "Veuillez entrer ou choisir un client.")
                return

            conn = self.connect_db()
            if not conn: return
            cursor = conn.cursor()

            # --- ✅ NOUVEAU : VÉRIFICATION OBLIGATOIRE DU CRÉDIT CLIENT ---
            try:
                # Récupérer le crédit du client
                cursor.execute("SELECT credit FROM tb_client WHERE nomcli = %s AND deleted = 0", (client_nom,))
                result = cursor.fetchone()
                
                if result:
                    limite_credit = result[0]
                    
                    # Calculer le total global de la vente actuelle (tous magasins confondus)
                    total_general_vente = 0.0
                    for d in self.detail_vente:
                        qtvente = float(d['qtvente'])
                        prixunit = float(d['prixunit'])
                        remise = float(d.get('remise', 0))
                        montant_ligne = qtvente * prixunit * (1 - remise / 100)
                        total_general_vente += montant_ligne
                    
                    # 🚫 BLOCAGE SI DÉPASSEMENT DU CRÉDIT
                    if limite_credit is not None and total_general_vente > limite_credit:
                        messagebox.showerror(
                            "❌ Crédit Dépassé", 
                            f"ENREGISTREMENT BLOQUÉ !\n\n"
                            f"Client : {client_nom}\n"
                            f"Montant total vente : {self.formater_nombre(total_general_vente)} Ar\n"
                            f"Crédit autorisé : {self.formater_nombre(limite_credit)} Ar\n"
                            f"Dépassement : {self.formater_nombre(total_general_vente - limite_credit)} Ar\n\n"
                            f"Veuillez réduire le montant ou augmenter le crédit du client."
                        )
                        return  # ⛔ ARRÊT DE L'ENREGISTREMENT
                else:
                    # Si le client n'existe pas encore (nouveau client), on continue car crédit = 0 par défaut
                    pass
            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur lors de la vérification du crédit : {e}")
                return

            # --- SUITE DU CODE ORIGINAL (INSERTION) ---
            # 1. Gestion du Client
            idclient = self.client_map.get(client_nom)
            if not idclient: 
                try:
                    cursor.execute("""
                        INSERT INTO tb_client (nomcli, deleted) 
                        VALUES (%s, 0) RETURNING idclient
                    """, (client_nom,))
                    idclient = cursor.fetchone()[0]
                    conn.commit() # Commit pour créer le client
                    self.client_map[client_nom] = idclient
                except Exception as e:
                    conn.rollback()
                    messagebox.showerror("Erreur", f"Impossible d'ajouter le client : {e}")
                    return

            try:
                cursor = conn.cursor()
                try:
                    date_vente = datetime.strptime(date_vente_str, "%d/%m/%Y").date()
                except ValueError:
                    messagebox.showerror("Erreur de Date", "Format de date invalide (attendu: JJ/MM/AAAA).")
                    return
            
                # 🔥 NOUVEAU: Grouper les détails par magasin
                details_par_magasin = {}
                for detail in self.detail_vente:
                    idmag = detail['idmag']
                    if idmag not in details_par_magasin:
                        details_par_magasin[idmag] = []
                    details_par_magasin[idmag].append(detail)
            
                # Réinitialiser le dictionnaire des IDs de vente
                self.idventes_par_magasin = {}
                factures_creees = []
            
                # 🔥 NOUVEAU: Créer une facture par magasin
                for idmag, details_mag in details_par_magasin.items():
                    # ✅ Calculer le total pour ce magasin avec conversion en float
                    total_magasin = 0
                    for d in details_mag:
                        qtvente = float(d['qtvente'])
                        prixunit = float(d['prixunit'])
                        remise = float(d.get('remise', 0))
                        montant_ligne = qtvente * prixunit * (1 - remise / 100)
                        total_magasin += montant_ligne
        
                    # Récupérer le nom du magasin
                    nom_magasin = details_mag[0]['designationmag']
                
                    # Générer une référence unique pour ce magasin
                    annee = datetime.now().year
                    cursor.execute("""
                        SELECT refvente FROM tb_vente 
                        WHERE refvente ILIKE %s 
                        ORDER BY id DESC 
                        LIMIT 1
                    """, (f"%{annee}-FA-%",))
                
                    derniere_ref = cursor.fetchone()
                    nouveau_numero = 1
                
                    if derniere_ref:
                        parts = derniere_ref[0].split('-')
                        if len(parts) == 3 and parts[1] == 'FA':
                            try:
                                partie_num = parts[-1]
                                nouveau_numero = int(partie_num) + 1
                            except ValueError:
                                nouveau_numero = 1
                
                    ref_facture_mag = f"{annee}-FA-{nouveau_numero:05d}"
                
                    # Créer la facture pour ce magasin
                    sql_vente = """
                        INSERT INTO tb_vente (refvente, dateregistre, description, iduser, idclient, totmtvente, idmag, deleted) 
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 0) 
                        RETURNING id
                    """
                    desc_with_mag = f"{description} - {nom_magasin}"
                    params = (ref_facture_mag, date_vente, desc_with_mag, self.id_user_connecte, idclient, total_magasin, idmag)
                
                    print(f"➕ INSERT Facture pour magasin {nom_magasin}: {ref_facture_mag}")
                    cursor.execute(sql_vente, params)
                    idvente = cursor.fetchone()[0]
                
                    # Stocker l'ID de vente pour ce magasin
                    self.idventes_par_magasin[idmag] = idvente
                
                    # Insérer les détails pour cette facture
                    sql_vente_detail = """
                        INSERT INTO tb_ventedetail (idvente, idarticle, idunite, qtvente, prixunit, remise, idmag)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """
                    details_a_inserer = []
                    for detail in details_mag:
                        details_a_inserer.append((
                            idvente,
                            detail['idarticle'],
                            detail['idunite'],
                            detail['qtvente'],
                            detail['prixunit'],
                            detail.get('remise', 0),  # ✅ Ajout remise
                            detail['idmag']
                        ))

                    cursor.executemany(sql_vente_detail, details_a_inserer)
                
                    factures_creees.append({
                        'ref': ref_facture_mag,
                        'magasin': nom_magasin,
                        'total': total_magasin,
                        'idvente': idvente
                    })
                
                    print(f"✅ Facture {ref_facture_mag} créée pour {nom_magasin} - Total: {self.formater_nombre(total_magasin)} Ar")

                # Commit de toutes les factures
                conn.commit()
            
                # Message de succès avec le détail de toutes les factures
                message_factures = "\n".join([
                    f"• {f['ref']} ({f['magasin']}): {self.formater_nombre(f['total'])} Ar" 
                    for f in factures_creees
                ])
            
                total_general = sum(f['total'] for f in factures_creees)
            
                messagebox.showinfo("Succès", 
                    f"{len(factures_creees)} facture(s) créée(s) avec succès:\n\n{message_factures}\n\nTotal général: {self.formater_nombre(total_general)} Ar")
            
                # Mettre à jour l'interface
                self.mode_modification = True
                self.btn_enregistrer.configure(
                    text="📄 Modifier les Factures", 
                    fg_color="#ff9800", 
                    hover_color="#f57c00",
                    state="normal"
                )
                self.btn_imprimer.configure(state="normal")
                self.btn_charger_proforma.configure(state="disabled")

            except psycopg2.errors.UniqueViolation as e:
                conn.rollback()
                messagebox.showerror(
                    "Erreur de doublon", 
                    f"Une des factures existe déjà dans la base de données.\n\nDétails: {e}"
                )
            except Exception as e:
                conn.rollback()
                messagebox.showerror("Erreur", f"Une erreur s'est produite: {e}")
                import traceback
                traceback.print_exc()
            finally:
                if 'cursor' in locals() and cursor: cursor.close()
                if conn: conn.close()
    
        finally:
            self._enregistrement_en_cours = False
            self.btn_enregistrer.configure(state="normal")

    def open_impression_dialogue(self):
        """Ouvre un dialogue pour choisir quelle facture imprimer."""
        if not self.idventes_par_magasin:
            messagebox.showwarning("Attention", "Veuillez d'abord enregistrer les factures.")
            return
    
        # Créer une fenêtre de sélection
        fen = ctk.CTkToplevel(self)
        fen.title("Sélectionner la facture à imprimer")
        fen.geometry("600x400")
        fen.grab_set()
    
        frame = ctk.CTkFrame(fen)
        frame.pack(fill="both", expand=True, padx=10, pady=10)
    
        ctk.CTkLabel(frame, text="Sélectionnez la facture à imprimer:", 
                 font=ctk.CTkFont(size=14, weight="bold")).pack(pady=10)
    
        # Liste des factures
        listbox_frame = ctk.CTkFrame(frame)
        listbox_frame.pack(fill="both", expand=True, pady=10)
    
        colonnes = ("ID Vente", "Magasin", "N° Facture", "Montant")
        tree = ttk.Treeview(listbox_frame, columns=colonnes, show='headings', height=10)
    
        tree.heading("ID Vente", text="ID")
        tree.heading("Magasin", text="Magasin")
        tree.heading("N° Facture", text="N° Facture")
        tree.heading("Montant", text="Montant")
    
        tree.column("ID Vente", width=0, stretch=False)
        tree.column("Magasin", width=200)
        tree.column("N° Facture", width=150)
        tree.column("Montant", width=150, anchor='e')
    
        tree.pack(fill="both", expand=True)
    
        # Charger les factures
        conn = self.connect_db()
        if conn:
            try:
                cursor = conn.cursor()
                for idmag, idvente in self.idventes_par_magasin.items():
                    cursor.execute("""
                        SELECT v.refvente, v.totmtvente, m.designationmag
                        FROM tb_vente v
                        INNER JOIN tb_magasin m ON v.idmag = m.idmag
                        WHERE v.id = %s
                    """, (idvente,))
                    result = cursor.fetchone()
                    if result:
                        ref, total, mag = result
                        tree.insert('', 'end', values=(idvente, mag, ref, self.formater_nombre(total)))
            finally:
                cursor.close()
                conn.close()

        def imprimer_selectionnee():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("Attention", "Veuillez sélectionner une facture")
                return
        
            values = tree.item(selection[0])['values']
            idvente = values[0]
        
            fen.destroy()
            self.imprimer_facture_unique(idvente)
    
        def imprimer_toutes():
            fen.destroy()
            for idvente in self.idventes_par_magasin.values():
                self.imprimer_facture_unique(idvente)
            messagebox.showinfo("Impression", f"{len(self.idventes_par_magasin)} facture(s) générée(s).")
    
        # Boutons
        btn_frame = ctk.CTkFrame(frame)
        btn_frame.pack(fill="x", pady=10)
    
        ctk.CTkButton(btn_frame, text="❌ Annuler", command=fen.destroy, 
                  fg_color="#d32f2f", hover_color="#b71c1c").pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🖨️ Imprimer Toutes", command=imprimer_toutes,
                  fg_color="#1976d2", hover_color="#1565c0").pack(side="right", padx=5)
        ctk.CTkButton(btn_frame, text="✅ Imprimer Sélection", command=imprimer_selectionnee,
                  fg_color="#2e7d32", hover_color="#1b5e20").pack(side="right", padx=5)


    def imprimer_facture_unique(self, idvente: int):
        """Imprime une facture spécifique."""
        data = self.get_data_facture(idvente)
    
        if not data or not data.get('vente'):
            messagebox.showerror("Erreur", f"Impossible de récupérer les données de la facture (ID: {idvente}).")
            return
    
        try:
            choice_dialog = SimpleDialogWithChoice(
                self, 
                title="Choix du format d'impression", 
                message="Veuillez sélectionner le format de la facture à imprimer:"
            )
            result = choice_dialog.result
        except Exception as e:
            messagebox.showerror("Erreur de Dialogue", f"Impossible d'ouvrir la fenêtre de choix : {e}")
            return
    
        if result == "A5 PDF (Paysage)":
            filename = f"Facture_{data['vente']['refvente']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            self.generate_pdf_a5(data, filename)
            self.open_file(filename)
        elif result == "Ticket 80mm":
            filename = f"Ticket_{data['vente']['refvente']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            self.generate_ticket_80mm(data, filename)
            self.open_file(filename)


    def open_file(self, filename):
        """Ouvre le fichier généré avec le programme par défaut."""
        try:
            if sys.platform == 'win32':
                os.startfile(filename)
            elif sys.platform == 'darwin':
                os.system(f'open "{filename}"')
            else:
                os.system(f'xdg-open "{filename}"')
        except Exception as e:
            pass # Ignorer les erreurs d'ouverture de fichier

    def get_data_facture(self, idvente: int) -> Optional[Dict[str, Any]]:
        """Récupère toutes les données nécessaires pour l'impression d'une facture."""
        print(f"\n{'='*60}")
        print(f"🔍 GET_DATA_FACTURE - ID Vente: {idvente}")
        print(f"{'='*60}")

        conn = self.connect_db()
        if not conn:
            print("❌ ERREUR: Connexion DB impossible")
            return None

        data = {
            'societe': self.infos_societe,
            'vente': None,
            'utilisateur': None,
            'details': []
        }

        try:
            cursor = conn.cursor()

            # DEBUG: Vérifier que l'ID existe dans la table
            cursor.execute("SELECT COUNT(*) FROM tb_vente WHERE id = %s", (idvente,))
            count = cursor.fetchone()[0]
            print(f"📊 Nombre de ventes trouvées avec id={idvente}: {count}")

            # 1. Infos Vente & Client
            sql_vente = """
                SELECT 
                    v.refvente, v.dateregistre, v.description, 
                    u.nomuser, u.prenomuser, 
                    c.nomcli, c.adressecli, c.contactcli
                FROM tb_vente v 
                INNER JOIN tb_users u ON v.iduser = u.iduser 
                LEFT JOIN tb_client c ON v.idclient = c.idclient 
                WHERE v.id = %s
            """
            print(f"🔍 Exécution requête vente avec id={idvente}")
            cursor.execute(sql_vente, (idvente,))
            result = cursor.fetchone()
    
            if not result:
                print(f"❌ ERREUR: Aucune vente trouvée pour id={idvente}")
                return None
    
            print(f"✅ Vente trouvée: {result[0]}")
    
            (refvente, dateregistre, description, nomuser, prenomuser, nomcli, adressecli, contactcli) = result

            data['vente'] = {
                'refvente': refvente,
                'dateregistre': dateregistre.strftime("%d/%m/%Y"),
                'description': description,
            }
            data['utilisateur'] = {
                'nomuser': nomuser,
                'prenomuser': prenomuser,
            }
            data['client'] = {
                'nomcli': nomcli or "Client Divers",
                'adressecli': adressecli or "N/A",
                'contactcli': contactcli or "N/A",
            }
    
            # 2. Détails de vente AVEC REMISE ✅
            sql_details = """
                SELECT 
                    u.codearticle, a.designation, u.designationunite, 
                    vd.qtvente, vd.prixunit, COALESCE(vd.remise, 0) as remise, m.designationmag
                FROM tb_ventedetail vd 
                INNER JOIN tb_article a ON vd.idarticle = a.idarticle 
                INNER JOIN tb_unite u ON vd.idunite = u.idunite
                INNER JOIN tb_magasin m ON vd.idmag = m.idmag
                WHERE vd.idvente = %s
                ORDER BY a.designation
            """
            print(f"🔍 Exécution requête détails pour idvente={idvente}")
            cursor.execute(sql_details, (idvente,))
            details_rows = cursor.fetchall()
    
            print(f"📦 Nombre de détails trouvés: {len(details_rows)}")
    
            # ✅ Calcul avec remise
            data['details'] = []
            for row in details_rows:
                code_article = row[0]
                designation = row[1]
                unite = row[2]
                qte = float(row[3])
                prixunit = float(row[4])
                remise = float(row[5])
                magasin = row[6]
            
                montant_ht = qte * prixunit
                montant_remise = montant_ht * (remise / 100)
                montant_ttc = montant_ht - montant_remise
            
                data['details'].append({
                    'code_article': code_article,
                    'designation': designation,
                    'unite': unite,
                    'qte': qte,
                    'prixunit': prixunit,
                    'remise': remise,
                    'magasin': magasin,
                    'montant_ht': montant_ht,
                    'montant_remise': montant_remise,
                    'montant_ttc': montant_ttc
                })
    
            print(f"✅ Données complètes récupérées avec succès")
            print(f"{'='*60}\n")

            return data

        except Exception as e:
            print(f"❌ ERREUR CRITIQUE dans get_data_facture: {str(e)}")
            import traceback
            traceback.print_exc()
            messagebox.showerror("Erreur", f"Erreur lors de la récupération des données de facture : {e}")
            return None
        finally:
            if 'cursor' in locals() and cursor:
                cursor.close()
            if conn:
                conn.close()

    # ==============================================================================
    # MÉTHODES D'IMPRESSION PDF A5
    # ==============================================================================

    def generate_pdf_a5(self, data: Dict[str, Any], filename: str):
        """Génère le PDF de la facture au format A5 Portrait avec remise."""
        
         # ✅ Vérification de sécurité
        if not hasattr(self, 'infos_societe') or self.infos_societe is None:
            self.charger_infos_societe()
    
        # ✅ Protection supplémentaire
        if self.infos_societe is None:
            self.infos_societe = {
            'nomsociete': 'NOM SOCIÉTÉ',
            'adressesociete': 'N/A',
            'villesociete': 'N/A',
            'contactsociete': 'N/A',
            'nifsociete': 'N/A',
            'statsociete': 'N/A',
            'cifsociete': 'N/A',
            'ambleme': '',
            'autre': ''
            }
    
        styles = getSampleStyleSheet()
        style_normal = styles['Normal']
    
        # Maintenant cette ligne ne causera plus d'erreur
        infos = self.infos_societe  # ✅ Utiliser self.infos_societe au lieu de charger_infos_societe()
        txt_ambleme = infos.get("ambleme", "")
        txt_autre = infos.get("autre", "")
    
        # ✅ CHANGEMENT: A5 en PORTRAIT (pas landscape)
        doc = SimpleDocTemplate(
            filename, 
            pagesize=A5,  # ✅ Suppression de landscape()
            leftMargin=20,  # ✅ Marges réduites
            rightMargin=20, 
            topMargin=20, 
            bottomMargin=20
        )
        elements = []
        styles = getSampleStyleSheet()
        societe = data['societe']
        client = data['client']
    
        # ✅ Styles de tableau avec police réduite
        style_table = TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0277bd')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (3, 1), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8),  # ✅ Taille en-tête tableau
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),  # ✅ Padding réduit
            ('TOPPADDING', (0, 0), (-1, 0), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 7),  # ✅ Taille corps tableau
            ('BOTTOMPADDING', (0, 1), (-1, -1), 3),
            ('TOPPADDING', (0, 1), (-1, -1), 3),
        ])
    
        
        
        # --- 1. EN-TÊTE SOCIÉTÉ ---
        style_header = styles['Normal'].clone('HeaderStyle')  # ✅ Clone pour éviter modification globale
        style_header.fontSize = 7  # ✅ Taille réduite
        style_header.alignment = 1  # Centré
    
        adresse = societe.get('adressesociete', 'N/A')
        ville = societe.get('villesociete', 'N/A')
        contact = societe.get('contactsociete', 'N/A')
        infos_legales = f"NIF: {societe.get('nifsociete', 'N/A')} | STAT: {societe.get('statsociete', 'N/A')} | CIF: {societe.get('cifsociete', 'N/A')}"

        # ✅ Titre société avec taille réduite
        style_titre = styles['Heading3'].clone('TitreStyle')
        style_titre.fontSize = 11
        style_titre.alignment = 1
    
        elements.append(Paragraph(f"<b>{societe.get('nomsociete', 'NOM SOCIÉTÉ')}</b>", style_titre))
        elements.append(Paragraph(f"{adresse}, {ville} - Tél: {contact}", style_header))
        elements.append(Paragraph(infos_legales, style_header))
        elements.append(Spacer(1, 10))  # ✅ Espace réduit

        # --- 2. TITRE FACTURE ---
        style_facture = styles['Heading2'].clone('FactureStyle')
        style_facture.fontSize = 12
        style_facture.alignment = 1
    
        p_titre = Paragraph(f"<b>FACTURE N°{data['vente']['refvente']}</b>", style_facture)
        elements.append(p_titre)
        elements.append(Spacer(1, 8))

        # --- 3. Informations générales ---
        style_info = styles['Normal'].clone('InfoStyle')
        style_info.fontSize = 7
    
        data_header = [
            [Paragraph('<b>Date:</b>', style_info), Paragraph(data['vente']['dateregistre'], style_info), 
            Paragraph('<b>Client:</b>', style_info), Paragraph(client['nomcli'], style_info)],
            [Paragraph('<b>Adresse:</b>', style_info), Paragraph(client['adressecli'], style_info), 
            Paragraph('<b>Contact:</b>', style_info), Paragraph(client['contactcli'], style_info)],
            [Paragraph('<b>Désignation:</b>', style_info), Paragraph(data['vente']['description'] or '', style_info), 
            Paragraph('<b>Vendeur:</b>', style_info), 
            Paragraph(f"{data['utilisateur']['prenomuser']} {data['utilisateur']['nomuser']}", style_info)],
        ]
    
        # ✅ Largeurs adaptées au format portrait A5
        table_header = Table(data_header, colWidths=[60, 130, 60, 130])
        table_header.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 7),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))
        elements.append(table_header)
        elements.append(Spacer(1, 10))

        # --- 4. TABLEAU DES DÉTAILS AVEC REMISE ---
        table_data = [
            ['Code', 'Désignation', 'Unité', 'Qté', 'P.U.', 'Rem.%', 'HT', 'TTC']
        ]
    
        total_ht = 0.0
        total_remise = 0.0
        total_ttc = 0.0
    
        style_cell = styles['Normal'].clone('CellStyle')
        style_cell.fontSize = 7
        style_cell.leading = 8
    
        for detail in data['details']:
            montant_ht = detail['montant_ht']
            montant_remise_ligne = detail['montant_remise']
            montant_ttc_ligne = detail['montant_ttc']
        
            total_ht += montant_ht
            total_remise += montant_remise_ligne
            total_ttc += montant_ttc_ligne
        
            # ✅ Utilisation de Paragraph pour gérer le texte long
            table_data.append([
                Paragraph(str(detail['code_article'] or ''), style_cell),
                Paragraph(str(detail['designation'] or ''), style_cell),
                Paragraph(str(detail['unite'] or ''), style_cell),
                self.formater_nombre(detail['qte']),
                self.formater_nombre(detail['prixunit']),
                self.formater_nombre(detail['remise']),
                self.formater_nombre(montant_ht),
                self.formater_nombre(montant_ttc_ligne)
            ])

        # ✅ Largeurs colonnes optimisées pour A5 Portrait
        col_widths = [40, 100, 40, 35, 40, 30, 45, 50]
        table_details = Table(table_data, colWidths=col_widths)
        table_details.setStyle(style_table)
        elements.append(table_details)
        elements.append(Spacer(1, 8))
    
        # --- 5. TABLEAU DES TOTAUX ---
        totals_data = [
            ['', 'TOTAL HT :', self.formater_nombre(total_ht)],
            ['', 'TOTAL REMISE :', self.formater_nombre(total_remise)],
            ['', 'TOTAL À PAYER :', self.formater_nombre(total_ttc)]
        ]
    
        table_totals = Table(totals_data, colWidths=[sum(col_widths[:-2]), col_widths[-2], col_widths[-1]])
        table_totals.setStyle(TableStyle([
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (1, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (1, 0), (-1, -1), 8),
            ('BACKGROUND', (1, 2), (-1, 2), colors.HexColor('#f0f0f0')),
            ('FONTNAME', (1, 2), (-1, 2), 'Helvetica-Bold'),
            ('TEXTCOLOR', (1, 2), (-1, 2), colors.HexColor('#d32f2f')),
            ('FONTSIZE', (1, 2), (-1, 2), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
        ]))
        elements.append(table_totals)
        elements.append(Spacer(1, 10))
    
        # Montant en lettres
        total_lettres = nombre_en_lettres_fr(total_ttc)
        style_lettres = styles['Normal'].clone('LettresStyle')
        style_lettres.fontSize = 8
    
        elements.append(Paragraph(f"<b>Arrêté la présente facture à la somme de:</b> {total_lettres}", style_lettres))
        elements.append(Spacer(1, 20))

        # --- 6. SIGNATURES ---
        style_signature = styles['Normal'].clone('SignatureStyle')
        style_signature.fontSize = 8
        style_signature.alignment = 1
    
        signature_data = [
            [Paragraph("Nous ne sommes pas responsables des avaries ou pertes des marchandises nons récupérés au delà de 15 jour", style_signature)]
            [Paragraph("Le Client", style_signature), '', Paragraph("Signature et cachet du Vendeur", style_signature)]
        ]
        table_signature = Table(signature_data, colWidths=[120, 140, 120])
        table_signature.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('TOPPADDING', (0, 0), (-1, -1), 15),
        ]))
        elements.append(table_signature)

        doc.build(elements)
        
    # ==============================================================================
    # MÉTHODES D'IMPRESSION TICKET 80MM (Texte Brut)
    # ==============================================================================

    def generate_ticket_80mm(self, data: Dict[str, Any], filename: str):
        """Génère un fichier texte brut pour un ticket de caisse 80mm avec remise."""
        MAX_WIDTH = 40
        societe = data['societe']
        vente = data['vente']
        client = data['client']
        details = data['details']

        def center(text):
            return text.center(MAX_WIDTH)

        def line():
            return "=" * MAX_WIDTH
    
        def line_simple():
            return "-" * MAX_WIDTH

        content = []

        # --- EN-TÊTE SOCIÉTÉ ---
        content.append(center(societe.get('nomsociete', 'NOM SOCIÉTÉ')))
        content.append(center(societe.get('adressesociete', 'N/A')))
        content.append(center(f"Tél: {societe.get('contactsociete', 'N/A')}"))
        content.append(line())

        # --- INFOS FACTURE ---
        content.append(center(f"FACTURE N° {vente['refvente']}"))
        content.append(f"Date: {vente['dateregistre']}")
        content.append(f"Client: {client['nomcli']}")
        if vente['description']:
            content.append(f"Désign: {vente['description']}")
        content.append(line())

        # --- DÉTAILS AVEC REMISE ✅ ---
        total_ht = 0.0
        total_remise = 0.0
        total_ttc = 0.0
    
        for detail in details:
            # Désignation
            designation_lines = textwrap.wrap(detail['designation'], MAX_WIDTH)
            content.extend(designation_lines)
        
            # Quantité et prix unitaire
            qte_str = self.formater_nombre(detail['qte'])
            prixunit_str = self.formater_nombre(detail['prixunit'])
            content.append(f"{qte_str} {detail['unite']} x {prixunit_str}")
        
            # Montant HT
            montant_ht = detail['montant_ht']
            content.append(f"  Montant HT: {self.formater_nombre(montant_ht)}")
        
            # Remise si applicable
            if detail['remise'] > 0:
                content.append(f"  Remise {self.formater_nombre(detail['remise'])}%: -{self.formater_nombre(detail['montant_remise'])}")
        
            # Montant TTC
            montant_ttc_ligne = detail['montant_ttc']
            content.append(f"  Net à payer: {self.formater_nombre(montant_ttc_ligne)}")
        
            total_ht += montant_ht
            total_remise += detail['montant_remise']
            total_ttc += montant_ttc_ligne
        
            content.append(line_simple())

        # --- TOTAUX ✅ ---
        content.append(line())
        content.append(f"TOTAL HT:    {self.formater_nombre(total_ht).rjust(MAX_WIDTH - 13)}")
        content.append(f"TOTAL REMISE: {self.formater_nombre(total_remise).rjust(MAX_WIDTH - 14)}")
        content.append(line())
        content.append(center("*** MONTANT À PAYER ***"))
        content.append(center(self.formater_nombre(total_ttc) + " Ar"))
        content.append(line())

        # TOTAL EN LETTRES
        total_lettres = nombre_en_lettres_fr(total_ttc)
        content.append(center("TOTAL EN LETTRES"))
        lines_en_lettres = textwrap.wrap(total_lettres, MAX_WIDTH, subsequent_indent='  ')
        content.extend(lines_en_lettres)
        content.append(line())

        # --- PIED DE PAGE ---
        content.append("\n")
        content.append(center("Merci de votre achat !"))
    
        with open(filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(content))

    # ==============================================================================
    # GESTION DES PROFORMAS (NOUVEAU)
    # ==============================================================================

    def open_recherche_proforma(self):
        """Ouvre une fenêtre de dialogue pour rechercher et sélectionner un proforma 'A Facturer'."""
        if self.mode_modification:
            messagebox.showwarning("Attention", "Veuillez d'abord terminer la modification de la facture actuelle.")
            return

        fenetre = ctk.CTkToplevel(self)
        fenetre.title("Charger un Proforma à Facturer")
        fenetre.geometry("900x500")
        fenetre.grab_set()

        main_frame = ctk.CTkFrame(fenetre)
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Zone de recherche
        search_frame = ctk.CTkFrame(main_frame)
        search_frame.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(search_frame, text="🔍 Rechercher N° Proforma ou Client:").pack(side="left", padx=5)
        entry_search = ctk.CTkEntry(search_frame, placeholder_text="Référence ou Nom client...", width=300)
        entry_search.pack(side="left", padx=5, fill="x", expand=True)
        
        # Treeview
        tree_frame = ctk.CTkFrame(main_frame)
        tree_frame.pack(fill="both", expand=True, pady=(0, 10))
        
        colonnes = ("ID", "Ref Proforma", "Date", "Client", "Montant Total", "Nb Lignes")
        tree = ttk.Treeview(tree_frame, columns=colonnes, show='headings', height=15)
        
        style = ttk.Style()
        style.configure("Treeview", rowheight=25, font=('Arial', 10)) 
        style.configure("Treeview.Heading", font=('Arial', 10, 'bold'))

        tree.heading("ID", text="ID")
        tree.heading("Ref Proforma", text="N° Proforma")
        tree.heading("Date", text="Date")
        tree.heading("Client", text="Client")
        tree.heading("Montant Total", text="Montant Total")
        tree.heading("Nb Lignes", text="Qté Lignes")
        
        tree.column("ID", width=0, stretch=False)
        tree.column("Ref Proforma", width=120, anchor='w')
        tree.column("Date", width=100, anchor='center')
        tree.column("Client", width=250, anchor='w')
        tree.column("Montant Total", width=120, anchor='e')
        tree.column("Nb Lignes", width=80, anchor='center')

        scrollbar = ctk.CTkScrollbar(tree_frame, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        def charger_proforma(filtre=""):
            conn = self.connect_db()
            if not conn: return
            try:
                cursor = conn.cursor()
                
                # Récupère tous les proformas avec statut 'A Facturer'
                sql = """
                    SELECT p.idprof, p.refprof, p.dateprof, c.nomcli, 
                           SUM(pd.qtlivprof * pd.prixunit) as total_montant, 
                           COUNT(pd.idprof) as nb_lignes
                    FROM tb_proforma p 
                    INNER JOIN tb_client c ON p.idclient = c.idclient 
                    LEFT JOIN tb_proformadetail pd ON p.idprof = pd.idprof 
                    WHERE p.deleted = 0 
                    AND p.statut = '✅ A Facturer'
                    AND (p.refprof ILIKE %s OR c.nomcli ILIKE %s)
                    GROUP BY p.idprof, p.refprof, p.dateprof, c.nomcli 
                    ORDER BY p.dateprof DESC
                """
                filtre_like = f"%{filtre}%"
                cursor.execute(sql, (filtre_like, filtre_like))
                proformas = cursor.fetchall()

                # Clear existing items
                for item in tree.get_children():
                    tree.delete(item)
                    
                for prof in proformas:
                    idprof, refprof, dateregistre, nomcli, total_montant, nb_lignes = prof
                    
                    date_str = dateregistre.strftime("%d/%m/%Y")
                    montant_str = self.formater_nombre(total_montant)

                    tree.insert('', 'end', values=(
                        idprof, 
                        refprof, 
                        date_str, 
                        nomcli, 
                        montant_str, 
                        nb_lignes
                    ))

            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur lors du chargement des proformas: {str(e)}")
            finally:
                if 'cursor' in locals() and cursor: cursor.close()
                if conn: conn.close()

        def rechercher(*args):
            charger_proforma(entry_search.get())

        entry_search.bind('<KeyRelease>', rechercher)
        
        def valider_selection():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("Attention", "Veuillez sélectionner un proforma")
                return

            values = tree.item(selection[0])['values']
            idprof = values[0]
            fenetre.destroy()
            self.charger_proforma_pour_vente(idprof)

        tree.bind('<Double-Button-1>', lambda e: valider_selection())

        # Boutons
        btn_frame = ctk.CTkFrame(main_frame)
        btn_frame.pack(fill="x")
        btn_annuler = ctk.CTkButton(btn_frame, text="❌ Annuler", command=fenetre.destroy, fg_color="#d32f2f", hover_color="#b71c1c")
        btn_annuler.pack(side="left", padx=5, pady=5)
        btn_valider = ctk.CTkButton(btn_frame, text="✅ Charger", command=valider_selection, fg_color="#2e7d32", hover_color="#1b5e20")
        btn_valider.pack(side="right", padx=5, pady=5)
        
        charger_proforma()

    def charger_proforma_pour_vente(self, idprof: int):
        """
        Charge les détails d'un proforma pour la création d'une vente.
        Les détails sont stockés temporairement, en attente de la sélection du magasin.
        """
        # Réinitialisation complète, y compris la référence de vente
        self.nouveau_facture() 
        self.reset_proforma_state() 
        
        conn = self.connect_db()
        if not conn: return
        
        try:
            cursor = conn.cursor()
            
            # 1. Récupérer l'entête du Proforma
            sql_prof = """
                SELECT 
                    p.refprof, p.observation, c.nomcli, c.idclient
                FROM 
                    tb_proforma p
                INNER JOIN 
                    tb_client c ON p.idclient = c.idclient
                WHERE 
                    p.idprof = %s AND p.deleted = 0
            """
            cursor.execute(sql_prof, (idprof,))
            proforma = cursor.fetchone()
            
            if not proforma:
                messagebox.showerror("Erreur", "Proforma introuvable.")
                return

            refprof, description_prof, nomcli, idclient = proforma
            
            # 2. Récupérer les détails du Proforma
            sql_details = """
                SELECT 
                    pd.idarticle, ua.codearticle, a.designation as nom_article,
                    pd.idunite, ua.designationunite as nom_unite, pd.qtlivprof as qtvente, pd.prixunit
                FROM 
                    tb_proformadetail pd
                INNER JOIN 
                    tb_article a ON pd.idarticle = a.idarticle
                INNER JOIN 
                    tb_unite ua ON pd.idunite = ua.idunite
                WHERE 
                    pd.idprof = %s
            """
            cursor.execute(sql_details, (idprof,))
            proforma_details = cursor.fetchall()

            # 3. Stocker les détails temporairement
            self.details_proforma_a_ajouter = []
            cols = ['idarticle', 'code_article', 'nom_article', 'idunite', 'nom_unite', 'qtvente', 'prixunit']
            
            for row in proforma_details:
                detail = dict(zip(cols, row))
                detail['idmag'] = None # Sera défini par l'utilisateur
                detail['designationmag'] = None # Sera défini par l'utilisateur
                self.details_proforma_a_ajouter.append(detail)


            # 4. Mettre à jour les champs d'en-tête (Client, Désignation)
            self.entry_client.delete(0, "end")
            self.entry_client.insert(0, nomcli)
            
            self.entry_designation.delete(0, "end")
            self.entry_designation.insert(0, f"Suivant Proforma n° {refprof}")

            self.client_map[nomcli] = idclient
            self.details_proforma_a_ajouter_idprof = idprof # Conserver l'ID du Proforma

            # 5. Mettre à jour l'interface
            self.detail_vente = [] # S'assurer que le tableau de vente est vide
            self.charger_details_treeview() # Recharge le treeview vide
            self.desactiver_entree_manuelle()
            self.afficher_bouton_ajouter_proforma()
            
            messagebox.showinfo("Proforma Chargé", 
                                f"Proforma N° {refprof} chargé.\n\nÉTAPE SUIVANTE: Veuillez sélectionner le 'Magasin de' (Dépôt) puis cliquez sur le bouton 'Ajouter Lignes Proforma' pour vérifier le stock et ajouter les lignes de vente.")

        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement du proforma: {str(e)}")
            self.reset_proforma_state()
        finally:
            if 'cursor' in locals() and cursor: cursor.close()
            if conn: conn.close()

    def ajouter_details_proforma_en_masse(self):
        """
        Ajoute tous les détails du proforma dans le tableau de vente,
        en vérifiant le stock pour le magasin sélectionné.
        """
        if not self.details_proforma_a_ajouter:
            messagebox.showwarning("Attention", "Aucun détail de proforma à ajouter.")
            return

        magasin_selectionne_nom = self.combo_magasin.get()
        idmag = self.magasin_map.get(magasin_selectionne_nom)
        
        if not idmag or magasin_selectionne_nom not in self.magasin_map:
            messagebox.showerror("Erreur", "Veuillez sélectionner un Magasin de sortie valide.")
            return
            
        details_ajoutes = 0
        details_non_ajoutes = []
        
        nouveaux_details_vente = []
        
        for detail_prof in self.details_proforma_a_ajouter:
            
            idarticle = detail_prof['idarticle']
            idunite = detail_prof['idunite']
            qtvente_demandee = detail_prof['qtvente']
            nom_article = detail_prof['nom_article']
            nom_unite = detail_prof['nom_unite']
            code_article = detail_prof['code_article']

            # 1. Vérification du Stock
            stock_disponible = self.calculer_stock_article(idarticle, idunite, idmag)
            
            if stock_disponible < qtvente_demandee:
                details_non_ajoutes.append(f"{code_article} ({nom_article}): Qté demandée {self.formater_nombre(qtvente_demandee)} {nom_unite}, Stock {self.formater_nombre(stock_disponible)} {nom_unite}.")
                continue
            
            # 2. Ajout à la liste des nouveaux détails
            nouveau_detail = {
                'idarticle': idarticle,
                'nom_article': nom_article,
                'idunite': idunite,
                'nom_unite': nom_unite,
                'code_article': code_article,
                'qtvente': qtvente_demandee, 
                'prixunit': detail_prof['prixunit'], 
                'designationmag': magasin_selectionne_nom,
                'idmag': idmag 
            }
            nouveaux_details_vente.append(nouveau_detail)
            details_ajoutes += 1

        if nouveaux_details_vente:
            self.detail_vente.extend(nouveaux_details_vente)
            self.charger_details_treeview() # Recharger le treeview
            
            # Mettre à jour le statut du proforma
            if self.details_proforma_a_ajouter_idprof:
                 self.marquer_proforma_comme_facture(self.details_proforma_a_ajouter_idprof)

        # Nettoyage et message final
        self.reset_proforma_state() 
        
        if details_non_ajoutes:
            details_str = "\n".join(details_non_ajoutes)
            messagebox.showwarning("Stock Insuffisant", 
                                   f"{details_ajoutes} ligne(s) ajoutée(s). Les articles suivants n'ont pas pu être ajoutés faute de stock disponible dans le magasin '{magasin_selectionne_nom}':\n\n{details_str}")
        else:
            messagebox.showinfo("Ajout Réussi", 
                                f"Toutes les {details_ajoutes} lignes du proforma ont été ajoutées avec succès à la facture.")

    def marquer_proforma_comme_facture(self, idprof: int):
        """Met à jour le statut du proforma dans la base de données après facturation."""
        conn = self.connect_db()
        if not conn: return
        
        try:
            cursor = conn.cursor()
            sql = """
                UPDATE tb_proforma 
                SET statut = %s, datefacturation = %s 
                WHERE idprof = %s
            """
            cursor.execute(sql, ('Facturé', datetime.now().date(), idprof))
            conn.commit()
            print(f"Proforma ID {idprof} marqué comme 'Facturé'.")
        except Exception as e:
            conn.rollback()
            print(f"Erreur lors de la mise à jour du statut du proforma: {str(e)}")
        finally:
            if 'cursor' in locals() and cursor: cursor.close()
            if conn: conn.close()

    def desactiver_entree_manuelle(self):
        """Désactive les champs d'entrée manuelle de détail de vente."""
        self.entry_article.configure(state="readonly") 
        self.entry_qtvente.configure(state="readonly") 
        self.entry_unite.configure(state="readonly") 
        self.entry_prixunit.configure(state="readonly") 
        self.btn_recherche_article.configure(state="disabled")
        self.btn_ajouter.grid_forget()

    def activer_entree_manuelle(self):
        """Réactive les champs d'entrée manuelle de détail de vente."""
        self.entry_article.configure(state="readonly")
        self.entry_qtvente.configure(state="normal")
        self.entry_unite.configure(state="readonly")
        self.entry_prixunit.configure(state="readonly")
        self.btn_recherche_article.configure(state="normal")
        # Réaffiche le bouton d'ajout manuel
        self.btn_ajouter.grid(row=1, column=5, padx=5, pady=5, sticky="w")
    
    def afficher_bouton_ajouter_proforma(self):
        """Affiche le bouton pour ajouter les détails du proforma en masse et le bouton d'annulation Proforma."""
        # Masque les boutons de détail standard
        self.btn_ajouter.grid_forget()
        self.btn_annuler_mod.grid_forget()
        
        # Affiche le bouton d'ajout en masse
        self.btn_ajouter_proforma_bulk.grid(row=1, column=5, padx=5, pady=5, sticky="w")
        
        # Ajout d'un bouton pour annuler le chargement du proforma temporaire
        self.btn_annuler_proforma = ctk.CTkButton(self.btn_ajouter_proforma_bulk.master, 
                                                  text="✖️ Annuler Proforma", 
                                                  command=self.reset_proforma_state, 
                                                  fg_color="#d32f2f", hover_color="#b71c1c")
        self.btn_annuler_proforma.grid(row=1, column=6, padx=5, pady=5, sticky="w")
        
        # Désactiver les autres boutons principaux en cas de chargement Proforma
        self.btn_enregistrer.configure(state="disabled")
        self.btn_charger_proforma.configure(state="disabled")
        self.btn_search_client.configure(state="disabled")
        self.entry_client.configure(state="readonly")


    def masquer_bouton_ajouter_proforma(self):
        """Masque le bouton d'ajout en masse du proforma et restaure les boutons standards."""
        self.btn_ajouter_proforma_bulk.grid_forget()
        if hasattr(self, 'btn_annuler_proforma'):
             self.btn_annuler_proforma.grid_forget()
             del self.btn_annuler_proforma # Nettoyage
        # Restaure le bouton Annuler Modif. original
        self.btn_annuler_mod.grid(row=1, column=6, padx=5, pady=5, sticky="w") 

    def reset_proforma_state(self):
        """Réinitialise l'état après le chargement d'un proforma (sans le valider ou après validation)."""
        self.details_proforma_a_ajouter = None
        self.details_proforma_a_ajouter_idprof = None
        
        self.masquer_bouton_ajouter_proforma()
        self.activer_entree_manuelle()
        
        # Réactiver les contrôles principaux (seulement si nous ne sommes pas en mode modification de vente)
        if not self.mode_modification:
            self.btn_enregistrer.configure(state="normal")
            self.btn_charger_proforma.configure(state="normal")
            self.btn_search_client.configure(state="normal")
            self.entry_client.configure(state="normal")
        
        # Nettoyage des champs si la liste de détails est vide (sinon les détails de la vente sont conservés)
        if not self.detail_vente and not self.mode_modification:
            self.entry_client.delete(0, "end")
            self.entry_client.insert(0, "") 
            self.entry_designation.delete(0, "end")
            self.entry_designation.insert(0, "") 
            self.generer_reference() # Régénère une référence de facture si nouvelle vente
        
        self.reset_detail_form() # Assure le reset des champs de détail

    def verifier_code_autorisation(self, code_saisi):
        """Vérifie le code en gérant l'absence de connexion initiale"""
    
        # Si db_connection n'existe pas, on tente de la créer localement
        if not hasattr(self, 'db_connection') or self.db_connection is None:
            try:
                with open('config.json') as f:
                    config = json.load(f)
                    db_config = config['database']
                self.db_connection = psycopg2.connect(**db_config)
            except Exception as e:
                print(f"Erreur de connexion base de données : {e}")
                return False

        try:
            code_propre = str(code_saisi).strip()
            cursor = self.db_connection.cursor()
            # Utilisation de TRIM pour ignorer les espaces en base de données
            query = "SELECT 1 FROM tb_codeautorisation WHERE TRIM(code) = %s"
            cursor.execute(query, (code_propre,))
            result = cursor.fetchone()
            cursor.close()
            return result is not None
        except Exception as e:
            print(f"Erreur lors de la requête : {e}")
            return False

    def tentative_ouverture_avoir(self):
        """Lance le dialogue de vérification"""
        dialog = PasswordDialog("Autorisation Requise", "Entrez le code pour créer un avoir :")
        if dialog.result:
            if self.verifier_code_autorisation(dialog.result):
                self.ouvrir_la_page_avoir_réellement() # Votre ancienne fonction d'ouverture
            else:
                messagebox.showerror("Accès Refusé", "Code d'autorisation incorrect.")

    def ouvrir_la_page_avoir_réellement(self):
        """Ouvre la fenêtre PageAvoir dans un Toplevel."""
        # Si la fenêtre existe déjà, la mettre au premier plan
        if hasattr(self, 'fenetre_avoir') and self.fenetre_avoir.winfo_exists():
            self.fenetre_avoir.focus()
            return

        self.fenetre_avoir = ctk.CTkToplevel(self)
        self.fenetre_avoir.title("Création / Modification d'Avoir")
        self.fenetre_avoir.geometry("1200x600")
        
        # S'assurer que la fenêtre est modale (optionnel, mais recommandé)
        self.fenetre_avoir.grab_set()

        # Initialise PageAvoir dans la nouvelle fenêtre
        # NOTE : On passe 'self.id_user_connecte' pour que la PageAvoir sache qui est l'utilisateur
        page_avoir = PageAvoir(self.fenetre_avoir, id_user_connecte=self.id_user_connecte)
        page_avoir.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Ajout de la gestion de la fermeture de la fenêtre
        self.fenetre_avoir.protocol("WM_DELETE_WINDOW", self._fermer_fenetre_avoir)

    def _fermer_fenetre_avoir(self):
        """Détruit la fenêtre Avoir et supprime la référence."""
        self.fenetre_avoir.grab_release() # Libère le grab avant de détruire
        self.fenetre_avoir.destroy()
        # On supprime la référence pour que le prochain appel crée une nouvelle fenêtre
        if hasattr(self, 'fenetre_avoir'):
            del self.fenetre_avoir
        
        
            
    def _ouvrir_page_proforma(self):
        """Ouvre la fenêtre PageCommandeCli (Proforma) dans un Toplevel."""
        # Si la fenêtre existe déjà, la mettre au premier plan
        if hasattr(self, 'fenetre_proforma') and self.fenetre_proforma.winfo_exists():
            self.fenetre_proforma.focus()
            return

        self.fenetre_proforma = ctk.CTkToplevel(self)
        self.fenetre_proforma.title("Création / Modification de Proforma")
        self.fenetre_proforma.geometry("1200x600")
        
        # S'assurer que la fenêtre est modale
        self.fenetre_proforma.grab_set()

        # CORRECTION ICI : Changer 'id_user_connecte=' par 'iduser='
        page_proforma = PageCommandeCli(self.fenetre_proforma, iduser=self.id_user_connecte)
        
        page_proforma.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Ajout de la gestion de la fermeture de la fenêtre
        self.fenetre_proforma.protocol("WM_DELETE_WINDOW", self._fermer_fenetre_proforma)

    def _fermer_fenetre_proforma(self):
        """Détruit la fenêtre Proforma et supprime la référence."""
        self.fenetre_proforma.grab_release() # Libère le grab avant de détruire
        self.fenetre_proforma.destroy()
        # On supprime la référence pour que le prochain appel crée une nouvelle fenêtre
        if hasattr(self, 'fenetre_proforma'):
            del self.fenetre_proforma
            
    def ouvrir_suivi_depot(self):
        """Ouvre la fenêtre de suivi de stock par dépôt avec gestion d'import flexible."""
        try:
            # Tentative d'importation flexible
            try:
                from pages.page_SuiviStockDepot import PageSuiviStockDepot
            except ImportError:
                from page_SuiviStockDepot import PageSuiviStockDepot
        
            # Vérifier si la fenêtre est déjà ouverte
            if hasattr(self, 'fenetre_suivi') and self.fenetre_suivi.winfo_exists():
                self.fenetre_suivi.lift()
                self.fenetre_suivi.focus_force()
                return

            # Création de la fenêtre (CTkToplevel avec un 'k' minuscule)
            self.fenetre_suivi = ctk.CTkToplevel(self) 
            self.fenetre_suivi.title("Suivi Stock par Dépôt")
            self.fenetre_suivi.geometry("1100x650")
        
            # S'assurer qu'elle passe devant
            self.fenetre_suivi.after(200, lambda: self.fenetre_suivi.focus_force())
        
            # Charger le contenu
            self.page_depot = PageSuiviStockDepot(self.fenetre_suivi, iduser=self.id_user_connecte)
            self.page_depot.pack(fill="both", expand=True, padx=10, pady=10)
        
        except Exception as e:
            messagebox.showerror("Erreur d'ouverture", f"Impossible d'ouvrir la page : {e}")

    def verifier_alerte_stock_silencieuse(self):
        """Vérifie si un article est en alerte dépôt pour faire clignoter la cloche."""
        conn = self.connect_db()
        if conn:
            try:
                cursor = conn.cursor()
                # On cherche s'il existe au moins un article dont le stock <= alertdepot
                query = "SELECT COUNT(*) FROM tb_article WHERE deleted = 0 AND alertdepot >= 0" 
                # Note: Idéalement, utilisez votre fonction calculer_stock_article ici
                cursor.execute(query)
                count = cursor.fetchone()[0]
            
                # Si alerte trouvée
                if count > 0:
                    self.notif_stock_depot.configure(text_color="red")
                    winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS) # Son clochette Windows
                else:
                    self.notif_stock_depot.configure(text_color="gray")
                
            except: pass
            finally: conn.close()
    
        # Vérifier toutes les 5 minutes
        self.after(300000, self.verifier_alerte_stock_silencieuse)        

# --- Partie pour exécuter la fenêtre de test ---
if __name__ == "__main__":
    
    # Simulation de l'utilisateur connecté
    USER_ID = 1 
    
    try:
        app = ctk.CTk()
        app.title("Gestion de Vente")
        app.geometry("1200x600") 
        
        page_vente = PageVenteParMsin(app, id_user_connecte=USER_ID)
        page_vente.pack(fill="both", expand=True, padx=10, pady=10)
        
        app.mainloop()
        
    except Exception as e:
        print(f"Erreur critique lors de l'exécution: {e}")
        traceback.print_exc()