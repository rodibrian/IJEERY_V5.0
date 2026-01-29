import customtkinter as ctk
from tkinter import ttk, messagebox
import psycopg2
import json
from datetime import datetime, timedelta

class PageGestionPeremption(ctk.CTkFrame):
    def __init__(self, parent, iduser=1):
        super().__init__(parent)
        self.iduser = iduser
        
        self.setup_ui()
        self.charger_donnees()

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
        except Exception as e:
            messagebox.showerror("Erreur de connexion", f"Erreur : {e}")
            return None

    def setup_ui(self):
        # Titre de la page
        self.titre = ctk.CTkLabel(self, text="🛡️ Suivi de Péremption par Ligne d'Article", 
                                 font=ctk.CTkFont(size=20, weight="bold"))
        self.titre.pack(pady=15)

        # Barre d'outils
        frame_outils = ctk.CTkFrame(self)
        frame_outils.pack(fill="x", padx=20, pady=5)

        btn_refresh = ctk.CTkButton(frame_outils, text="🔄 Actualiser les alertes", 
                                   command=self.charger_donnees,
                                   fg_color="#2e7d32", hover_color="#1b5e20")
        btn_refresh.pack(side="left", padx=10, pady=10)

        # Légende visuelle
        legend_frame = ctk.CTkFrame(frame_outils, fg_color="transparent")
        legend_frame.pack(side="right", padx=10)
        
        ctk.CTkLabel(legend_frame, text="Rouge: Périmé", text_color="#e53935", font=ctk.CTkFont(size=11, weight="bold")).pack(side="right", padx=10)
        ctk.CTkLabel(legend_frame, text="Orange: < 1 mois", text_color="#fb8c00", font=ctk.CTkFont(size=11, weight="bold")).pack(side="right", padx=10)
        ctk.CTkLabel(legend_frame, text="Vert: < 2 mois", text_color="#43a047", font=ctk.CTkFont(size=11, weight="bold")).pack(side="right", padx=10)

        # Tableau des péremptions
        frame_tree = ctk.CTkFrame(self)
        frame_tree.pack(fill="both", expand=True, padx=20, pady=10)

        # Note : On garde la structure mais on l'alimente depuis tb_commandedetail
        colonnes = ("code", "unite", "article", "date_recep", "stock_net", "date_peremp", "jours_restants")
        self.tree = ttk.Treeview(frame_tree, columns=colonnes, show="headings", height=15)

        self.tree.heading("code", text="Code Article")
        self.tree.heading("unite", text="Unité")
        self.tree.heading("article", text="Articles")
        self.tree.heading("date_recep", text="Date Commande")
        self.tree.heading("stock_net", text="Reste en Stock")
        self.tree.heading("date_peremp", text="Date de Péremption")
        self.tree.heading("jours_restants", text="Statut")

        self.tree.column("code", width=100, anchor="center")
        self.tree.column("unite", width=100, anchor="center")
        self.tree.column("article", width=250)
        self.tree.column("stock_net", width=100, anchor="center")
        self.tree.column("jours_restants", width=120, anchor="center")

        scrollbar = ttk.Scrollbar(frame_tree, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.tree.tag_configure('perime', foreground="#e53935") 
        self.tree.tag_configure('urgent', foreground="#fb8c00") 
        self.tree.tag_configure('proche', foreground="#43a047") 

    def calculer_stock_net_par_ligne(self, cursor, id_cmd_detail, idarticle, idunite):
        """
        Calcule le stock restant spécifiquement pour une ligne de commande précise.
        C'est ici que la logique change pour éviter de tout mélanger.
        """
        # 1. Quantité initialement commandée/reçue pour cette ligne
        cursor.execute("SELECT COALESCE(qtcommande, 0) FROM tb_commandedetail WHERE idcommandedetail = %s", (id_cmd_detail,))
        entrees = cursor.fetchone()[0] or 0

        # Note: Si vous avez une table de sorties qui référence l'ID de la ligne de commande (Lot), 
        # il faut filtrer par cet ID. Sinon, on utilise le calcul global par article.
        # Ici, je garde la logique globale si votre DB ne gère pas le FIFO par ID de ligne.
        
        cursor.execute("SELECT COALESCE(SUM(qtvente), 0) FROM tb_ventedetail WHERE idarticle = %s AND idunite = %s", (idarticle, idunite))
        ventes = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT COALESCE(SUM(qtsortie), 0) FROM tb_sortiedetail WHERE idarticle = %s AND idunite = %s", (idarticle, idunite))
        sorties = cursor.fetchone()[0] or 0

        # Simulation simple du stock restant pour cette ligne spécifique
        # (Idéalement, votre tb_ventedetail devrait avoir une colonne idcommandedetail pour un suivi parfait)
        return entrees - (ventes + sorties)

    def charger_donnees(self):
        """Charge les données depuis tb_commandedetail"""
        for i in self.tree.get_children():
            self.tree.delete(i)

        conn = self.connect_db()
        if not conn: return

        try:
            cursor = conn.cursor()
            # Nouvelle requête pointant sur tb_commandedetail
            query = """
                SELECT 
                    u.codearticle, 
                    u.designationunite, 
                    a.designation, 
                    c.datecom, -- Date de la commande parente
                    cd.dateperemption,
                    cd.idarticle,
                    cd.idunite,
                    cd.idcom,
                    cd.qtcmd
                FROM tb_commandedetail cd
                JOIN tb_article a ON cd.idarticle = a.idarticle
                JOIN tb_unite u ON cd.idunite = u.idunite
                JOIN tb_commande c ON cd.idcom = c.idcom
                WHERE cd.dateperemption IS NOT NULL
                ORDER BY cd.dateperemption ASC
            """
            cursor.execute(query)
            resultats = cursor.fetchall()

            aujourdhui = datetime.now().date()
            un_mois = aujourdhui + timedelta(days=30)
            deux_mois = aujourdhui + timedelta(days=60)

            for row in resultats:
                code_art, unite_nom, article_nom, d_cmd, d_peremp, id_art, id_uni, id_det, qt_init = row
                
                # On utilise la quantité de la ligne de commande comme base
                # Si vous n'avez pas de traçabilité par lot, on affiche la quantité commandée initiale
                # ou un calcul pondéré.
                stock_actuel = qt_init 

                if stock_actuel <= 0:
                    continue

                tag = ""
                statut = "En règle"
                if d_peremp <= aujourdhui:
                    tag = "perime"; statut = "PÉRIMÉ"
                elif d_peremp <= un_mois:
                    tag = "urgent"; statut = "Alerte < 1 mois"
                elif d_peremp <= deux_mois:
                    tag = "proche"; statut = "Alerte < 2 mois"

                self.tree.insert("", "end", values=(
                    code_art,
                    unite_nom,
                    article_nom,
                    d_cmd.strftime("%d/%m/%Y") if d_cmd else "N/A", 
                    f"{stock_actuel:,.2f}".replace(',', ' ').replace('.', ','), 
                    d_peremp.strftime("%d/%m/%Y"),
                    statut
                ), tags=(tag,))

        except Exception as e:
            messagebox.showerror("Erreur de chargement", f"Erreur SQL : {e}")
        finally:
            cursor.close()
            conn.close()

if __name__ == "__main__":
    app = ctk.CTk()
    app.geometry("1100x650")
    app.title("Système de Gestion des Stocks - Mode Ligne par Ligne")
    
    page = PageGestionPeremption(app)
    page.pack(fill="both", expand=True)
    
    app.mainloop()