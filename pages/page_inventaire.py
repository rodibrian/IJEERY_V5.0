import customtkinter as ctk
from tkinter import messagebox
import psycopg2
import json
from datetime import datetime

class PageInventaire(ctk.CTkToplevel):
    def __init__(self, master, article_data, iduser):
        super().__init__(master)
        self.title(f"Inventaire - {article_data['designation']}")
        self.geometry("450x500")
        self.iduser = iduser
        self.article_data = article_data # Contient 'code' (codearticle)
        self.magasins_dict = {}

        self.attributes('-topmost', True)
        self.setup_ui()
        self.charger_magasins()

    def connect_db(self):
        try:
            with open('config.json') as f:
                config = json.load(f)
                db_config = config['database']
            return psycopg2.connect(
                host=db_config['host'], user=db_config['user'],
                password=db_config['password'], database=db_config['database'],
                port=db_config['port']
            )
        except Exception as e:
            messagebox.showerror("Erreur", f"Connexion impossible : {e}")
            return None

    def setup_ui(self):
        ctk.CTkLabel(self, text="📦 Ajustement d'Inventaire", font=("Arial", 18, "bold")).pack(pady=15)
        ctk.CTkLabel(self, text=f"Article: {self.article_data['designation']}\nCode: {self.article_data['code']}", 
                    font=("Arial", 12)).pack(pady=5)

        self.frame = ctk.CTkFrame(self)
        self.frame.pack(pady=10, padx=20, fill="both", expand=True)

        ctk.CTkLabel(self.frame, text="Magasin:").pack(pady=(10,0))
        self.combo_magasin = ctk.CTkComboBox(self.frame, width=250, command=self.afficher_stock_actuel)
        self.combo_magasin.pack(pady=5)

        self.label_stock_actuel = ctk.CTkLabel(self.frame, text="Stock actuel: --", 
                                                font=("Arial", 12, "bold"), 
                                                text_color="#1976d2")
        self.label_stock_actuel.pack(pady=(5,0))

        ctk.CTkLabel(self.frame, text="Quantité réelle comptée:").pack(pady=(10,0))
        self.entry_qt = ctk.CTkEntry(self.frame, width=250)
        self.entry_qt.pack(pady=5)

        ctk.CTkLabel(self.frame, text="Observation (Traçabilité):").pack(pady=(10,0))
        self.entry_obs = ctk.CTkEntry(self.frame, width=250)
        self.entry_obs.pack(pady=5)

        ctk.CTkButton(self.frame, text="Valider l'Inventaire", fg_color="#2e7d32", 
                      command=self.valider).pack(pady=20)

    def charger_magasins(self):
        conn = self.connect_db()
        if conn:
            cursor = conn.cursor()
            cursor.execute("SELECT idmag, designationmag FROM tb_magasin WHERE deleted = 0")
            rows = cursor.fetchall()
            self.magasins_dict = {r[1]: r[0] for r in rows}
            self.combo_magasin.configure(values=list(self.magasins_dict.keys()))
            if rows: 
                self.combo_magasin.set(rows[0][1])
                self.afficher_stock_actuel(rows[0][1])
            conn.close()

    def afficher_stock_actuel(self, magasin_nom=None):
        """Affiche le stock actuel basé sur le codearticle dans tb_stock"""
        if magasin_nom is None:
            magasin_nom = self.combo_magasin.get()
        
        idmag = self.magasins_dict.get(magasin_nom)
        code_article = self.article_data['code']
        
        conn = self.connect_db()
        if conn:
            cursor = conn.cursor()
            # Utilisation de codearticle au lieu de idarticle
            cursor.execute("""
                SELECT COALESCE(qtstock, 0) FROM tb_stock 
                WHERE codearticle = %s AND idmag = %s
            """, (code_article, idmag))
            res = cursor.fetchone()
            stock_actuel = res[0] if res else 0
            self.label_stock_actuel.configure(text=f"Stock actuel: {self.formater_nombre(stock_actuel)}")
            conn.close()

    def formater_nombre(self, nombre):
        try:
            return f"{float(nombre):,.2f}".replace(',', ' ').replace('.', ',').replace(' ', '.')
        except:
            return "0,00"

    def valider(self):
        mag_nom = self.combo_magasin.get()
        idmag = self.magasins_dict.get(mag_nom)
        obs = self.entry_obs.get()
        code_article = self.article_data['code']
        
        if not obs:
            messagebox.showwarning("Attention", "L'observation est obligatoire.")
            return

        conn = self.connect_db()
        if not conn: return

        try:
            nouveau = float(self.entry_qt.get().replace(',', '.'))
            cursor = conn.cursor()

            # 1. Lire ancien stock via codearticle
            cursor.execute("""
                SELECT COALESCE(qtstock, 0) FROM tb_stock 
                WHERE codearticle = %s AND idmag = %s
            """, (code_article, idmag))
            res = cursor.fetchone()
            ancien = res[0] if res else 0

            # 2. Insertion dans tb_inventaire via codearticle
            cursor.execute("""
                INSERT INTO tb_inventaire (codearticle, qtinventaire, observation, date, iduser, idmag) 
                VALUES (%s, %s, %s, NOW(), %s, %s)
            """, (code_article, nouveau, obs, self.iduser, idmag))

            # 3. Mise à jour ou Insertion dans tb_stock via codearticle
            cursor.execute("""
                UPDATE tb_stock SET qtstock = %s 
                WHERE codearticle = %s AND idmag = %s
            """, (nouveau, code_article, idmag))
            
            if cursor.rowcount == 0:
                cursor.execute("""
                    INSERT INTO tb_stock (codearticle, idmag, qtstock, qtalert, deleted)
                    VALUES (%s, %s, %s, 0, 0)
                """, (code_article, idmag, nouveau))

            # 4. Log de l'action (Toujours via codearticle)
            cursor.execute("""
                INSERT INTO tb_log_stock (codearticle, idmag, ancien_stock, nouveau_stock, iduser, type_action, date_action) 
                VALUES (%s, %s, %s, %s, %s, %s, NOW())
            """, (code_article, idmag, ancien, nouveau, self.iduser, f"INV: {obs}"))

            conn.commit()
            messagebox.showinfo("Succès", "Stock mis à jour !")
    
            # Rafraîchir la page stock parente
            if hasattr(self.master, 'charger_stocks'):
                self.master.charger_stocks() # Relance le calcul et l'affichage
    
            self.destroy()
            
        except ValueError:
            messagebox.showerror("Erreur", "Quantité saisie invalide.")
        except Exception as e:
            conn.rollback()
            messagebox.showerror("Erreur SQL", f"Détails : {str(e)}")
        finally:
            cursor.close()
            conn.close()