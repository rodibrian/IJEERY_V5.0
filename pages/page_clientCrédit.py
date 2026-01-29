import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog
import psycopg2
import json
import csv
import os
from typing import Optional, Dict, Any, List

# IMPORTER LA CLASSE DE PAIEMENT
try:
    from pages.page_pmtCredit import PagePmtCredit
except ImportError:
    class PagePmtCredit:
        def __init__(self, master, paiement_data: Dict[str, Any]):
            messagebox.showerror("Erreur", "Le fichier 'page_pmtCredit.py' est manquant ou contient une erreur.")

class PageClientCrédit(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master)
        self.grid(row=0, column=0, sticky="nsew")
        
        # 1. Configuration de la grille
        self.grid_rowconfigure(1, weight=1)      
        self.grid_columnconfigure(0, weight=1)   
        
        # 2. DÉFINITION DES VARIABLES (Crucial pour éviter AttributeError)
        self.total_montant_facture = ctk.StringVar(value="0,00 Ar")
        self.total_paye = ctk.StringVar(value="0,00 Ar")
        self.total_solde = ctk.StringVar(value="0,00 Ar")
        self.current_records = []

        # 3. CRÉATION DE L'INTERFACE
        self.create_widgets()
        
        # 4. CHARGEMENT DES DONNÉES
        self.load_data()

    def connect_db(self):
        """Connexion à la base de données PostgreSQL via config.json"""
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
            messagebox.showerror("Erreur d'encodage", f"Problème d'encodage : {err}")
            return None

    def on_double_click(self, event):
        selected_item = self.tree.focus()
        if not selected_item:
            return

        idx = self.tree.index(selected_item)
        data = self.current_records[idx]

        paiement_data = {
            "refvente": data[1],
            "montant_total": data[4], # C'est le float du solde
            "client": data[0],
            "id_client_reel": data[5]
        }

        try:
            pmt_window = PagePmtCredit(self.master, paiement_data)
            # On vérifie que la fenêtre existe avant d'attendre
            if pmt_window.winfo_exists():
                self.master.wait_window(pmt_window)
                
            # Rafraîchir après la fermeture
            self.load_data(self.search_entry.get())
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'ouvrir la fenêtre de paiement : {e}")

    def create_widgets(self):
        # Frame de recherche
        search_frame = ctk.CTkFrame(self)
        search_frame.grid(row=0, column=0, padx=20, pady=10, sticky="ew")
        
        self.search_entry = ctk.CTkEntry(search_frame, placeholder_text="Rechercher un client...")
        self.search_entry.pack(side="left", padx=10, pady=10, fill="x", expand=True)
        self.search_entry.bind("<KeyRelease>", lambda e: self.load_data(self.search_entry.get()))

        # Table (Treeview)
        tree_frame = ctk.CTkFrame(self)
        tree_frame.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")
        
        columns = ("Nom du Client", "N° Facture", "Montant Facture", "Payé", "Solde")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show='headings')
        
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, anchor="center")
        
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self.on_double_click)

        # Zone des totaux
        totals_frame = ctk.CTkFrame(self)
        totals_frame.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        
        ctk.CTkLabel(totals_frame, text="Total Factures:").grid(row=0, column=0, padx=5)
        ctk.CTkLabel(totals_frame, textvariable=self.total_montant_facture, font=("Arial", 12, "bold")).grid(row=0, column=1, padx=20)
        
        ctk.CTkLabel(totals_frame, text="Total Solde:").grid(row=0, column=2, padx=5)
        ctk.CTkLabel(totals_frame, textvariable=self.total_solde, font=("Arial", 12, "bold"), text_color="red").grid(row=0, column=3, padx=20)

    def load_data(self, filter_text=""):
        """Version avec débogage complet"""
        print("=" * 50)
        print("DÉBUT DE load_data")
        print(f"Filtre de recherche: '{filter_text}'")
    
        conn = self.connect_db()
        if not conn:
            print("❌ Échec de connexion à la base de données")
            return
    
        print("✅ Connexion à la base de données réussie")
    
        try:
            cursor = conn.cursor()
        
            # TEST 1: Vérifier si la table tb_vente contient des données
            print("\n--- TEST 1: Vérification de tb_vente ---")
            cursor.execute("SELECT COUNT(*) FROM tb_vente")
            count_vente = cursor.fetchone()[0]
            print(f"Nombre total de ventes: {count_vente}")
        
            # TEST 2: Vérifier les ventes avec idmode = 4
            print("\n--- TEST 2: Ventes avec idmode = 4 ---")
            cursor.execute("SELECT COUNT(*) FROM tb_vente WHERE idmode = 4")
            count_mode4 = cursor.fetchone()[0]
            print(f"Nombre de ventes avec idmode = 4: {count_mode4}")
        
            if count_mode4 == 0:
                print("⚠️ PROBLÈME: Aucune vente avec idmode = 4")
                print("Vérifiez les valeurs de idmode dans votre table:")
                cursor.execute("SELECT DISTINCT idmode FROM tb_vente ORDER BY idmode")
                modes = cursor.fetchall()
                print(f"Valeurs de idmode présentes: {[m[0] for m in modes]}")
                self.current_records = []
                self.update_ui()
                return
        
            # TEST 3: Afficher quelques exemples de ventes idmode = 4
            print("\n--- TEST 3: Exemples de ventes (idmode = 4) ---")
            cursor.execute("""
                SELECT v.refvente, v.totmtvente, v.idclient, c.nomcli 
                FROM tb_vente v
                LEFT JOIN tb_client c ON v.idclient = c.idclient
                WHERE v.idmode = 4
                LIMIT 3
            """)
            exemples = cursor.fetchall()
            for ex in exemples:
                print(f"  Ref: {ex[0]}, Montant: {ex[1]}, Client: {ex[3]}")
        
            # TEST 4: Vérifier les paiements
            print("\n--- TEST 4: Vérification des paiements ---")
            cursor.execute("SELECT COUNT(*) FROM tb_pmtcredit")
            count_pmt = cursor.fetchone()[0]
            print(f"Nombre total de paiements: {count_pmt}")
        
            # TEST 5: Requête principale avec détails
            print("\n--- TEST 5: Exécution de la requête principale ---")
            query = """
                SELECT 
                    c.nomcli, 
                    v.refvente, 
                    v.totmtvente, 
                    COALESCE(SUM(p.mtpaye), 0) as paye,
                    (v.totmtvente - COALESCE(SUM(p.mtpaye), 0)) as solde,
                    c.idclient
                FROM tb_vente v
                INNER JOIN tb_client c ON v.idclient = c.idclient
                LEFT JOIN tb_pmtcredit p ON v.refvente = p.refvente
                WHERE v.idmode = 4 
                GROUP BY c.nomcli, v.refvente, v.totmtvente, c.idclient
                ORDER BY c.nomcli, v.refvente
            """
        
            print("Exécution de la requête (SANS filtre HAVING)...")
            cursor.execute(query)
            all_records = cursor.fetchall()
            print(f"Nombre d'enregistrements (avant filtre solde): {len(all_records)}")
        
            if all_records:
                print("\nPremiers enregistrements trouvés:")
                for i, rec in enumerate(all_records[:3]):
                    print(f"  {i+1}. Client: {rec[0]}, Ref: {rec[1]}, Total: {rec[2]}, Payé: {rec[3]}, Solde: {rec[4]}")
        
            # TEST 6: Filtrer les soldes > 0
            print("\n--- TEST 6: Filtrage des soldes > 0 ---")
            self.current_records = [r for r in all_records if r[4] > 0]
            print(f"Nombre d'enregistrements avec solde > 0: {len(self.current_records)}")
        
            if len(self.current_records) == 0 and len(all_records) > 0:
                print("⚠️ PROBLÈME: Tous les soldes sont <= 0")
                print("Exemples de soldes:")
                for rec in all_records[:5]:
                    print(f"  Ref: {rec[1]}, Total: {rec[2]}, Payé: {rec[3]}, Solde: {rec[4]}")
        
            # TEST 7: Appliquer le filtre de recherche si nécessaire
            if filter_text:
                print(f"\n--- TEST 7: Application du filtre '{filter_text}' ---")
                before_filter = len(self.current_records)
                self.current_records = [r for r in self.current_records 
                                   if filter_text.lower() in r[0].lower()]
                print(f"Enregistrements après filtre: {len(self.current_records)} (avant: {before_filter})")
        
            print("\n--- MISE À JOUR DE L'INTERFACE ---")
            self.update_ui()
            print(f"✅ Fin de load_data - {len(self.current_records)} enregistrements affichés")
            print("=" * 50 + "\n")
        
        except psycopg2.Error as e:
            print(f"❌ ERREUR SQL: {e}")
            messagebox.showerror("Erreur SQL", f"Erreur lors de l'exécution de la requête : {e}")
        except Exception as e:
            print(f"❌ ERREUR GÉNÉRALE: {e}")
            import traceback
            traceback.print_exc()
            messagebox.showerror("Erreur", f"Erreur inattendue : {e}")
        finally:
            if cursor:
                cursor.close()
            conn.close()
            print("Connexion fermée\n")

    def update_ui(self):
        """Remplit le treeview et calcule les totaux à partir des records chargés"""
        # 1. Effacer les anciennes données
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        total_f = 0.0
        total_p = 0.0
        total_s = 0.0
        
        # 2. Insérer les nouvelles données
        for row in self.current_records:
            nom, ref, mt, paye, solde, id_cli = row
            
            self.tree.insert("", "end", values=(
                nom, 
                ref, 
                f"{mt:,.2f}".replace(',', ' ').replace('.', ','), 
                f"{paye:,.2f}".replace(',', ' ').replace('.', ','), 
                f"{solde:,.2f}".replace(',', ' ').replace('.', ',')
            ))
            
            total_f += float(mt)
            total_p += float(paye)
            total_s += float(solde)
            
        # 3. Mettre à jour les variables des labels (Totaux)
        self.total_montant_facture.set(f"{total_f:,.2f} Ar")
        self.total_paye.set(f"{total_p:,.2f} Ar")
        self.total_solde.set(f"{total_s:,.2f} Ar")

    def update_treeview(self, records):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for record in records:
            nom, ref, mt, paye, solde, id_cli = record 
            self.tree.insert("", "end", values=(nom, ref, f"{mt:,.2f}", f"{paye:,.2f}", f"{solde:,.2f}"), tags=('impaye',))
        
        total_facture = total_paye = total_solde = 0.0

        for record in records:
            # On déballe les 6 valeurs issues du SELECT
            nom, ref, mt, paye, solde, id_cli = record 
            
            total_facture += float(mt)
            total_paye += float(paye)
            total_solde += float(solde)
            
            # On n'affiche que les 5 premières colonnes dans l'interface
            self.tree.insert("", "end", values=(nom, ref, f"{mt:,.2f}", f"{paye:,.2f}", f"{solde:,.2f}"), tags=('impaye',))

        self.total_montant_facture.set(f"{total_facture:,.2f}")
        self.total_paye.set(f"{total_paye:,.2f}")
        self.total_solde.set(f"{total_solde:,.2f}")
    
    def export_to_excel(self):
        """
        Ouvre une boîte de dialogue pour enregistrer et exporte les données actuelles vers un fichier CSV.
        Calcule les totaux à partir des valeurs brutes pour éviter les erreurs de format.
        """
        if not self.current_records:
            messagebox.showinfo("Exportation", "Aucune donnée à exporter.")
            return

        # Définir un répertoire initial (Téléchargements est souvent le meilleur choix)
        try:
            initial_directory = os.path.join(os.path.expanduser('~'), 'Downloads')
        except:
             initial_directory = os.path.expanduser('~')
        
        # Ouvrir la boîte de dialogue Enregistrer sous...
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("Fichiers CSV", "*.csv"), ("Tous les fichiers", "*.*")],
            initialfile="credits_clients.csv",
            initialdir=initial_directory 
        )

        if not file_path:
            return

        try:
            # 1. Préparation des totaux à partir des données brutes
            total_facture_export = sum(r[2] for r in self.current_records)
            total_paye_export = sum(r[3] for r in self.current_records)
            total_solde_export = sum(r[4] for r in self.current_records)
            
            # 2. Écriture dans le fichier CSV
            with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
                # Utilisation du point-virgule comme délimiteur (Standard Excel en FR/EU)
                writer = csv.writer(csvfile, delimiter=';') 

                # Écrire les entêtes
                headers = ["Nom du Client", "N° Facture", "Montant Facture", "Payé", "Solde"]
                writer.writerow(headers)

                # Écrire les données
                for record in self.current_records:
                    row = list(record)
                    # Formatter les valeurs numériques pour l'export CSV : 
                    # utiliser le point (.) pour Python, puis remplacer par la virgule (,) pour Excel
                    row[2] = f"{record[2]:.2f}".replace('.', ',') # Montant Facture
                    row[3] = f"{record[3]:.2f}".replace('.', ',') # Payé
                    row[4] = f"{record[4]:.2f}".replace('.', ',') # Solde
                    
                    # Le nom du client et la refvente sont inchangés
                    row[0] = str(row[0]) # S'assurer que les noms de colonnes sont des chaînes
                    row[1] = str(row[1]) 
                    
                    writer.writerow(row)
                    
                # Écrire les totaux
                writer.writerow([])
                writer.writerow(["TOTAUX", "", 
                                 f"{total_facture_export:.2f}".replace('.', ','), 
                                 f"{total_paye_export:.2f}".replace('.', ','), 
                                 f"{total_solde_export:.2f}".replace('.', ',')])


            messagebox.showinfo("Exportation Réussie", f"Les données ont été exportées avec succès vers :\n{file_path}")

        except PermissionError:
            messagebox.showerror("Erreur de Permission (N° 13)", 
                                 "Accès refusé. Veuillez vérifier que le fichier n'est pas ouvert par Excel ou que vous avez les droits d'écriture dans ce répertoire. Essayez de lancer l'application en tant qu'administrateur si le problème persiste.")
        except Exception as e:
            # Cette erreur ne devrait plus se produire car nous utilisons des floats bruts.
            messagebox.showerror("Erreur d'Exportation", f"Une erreur inattendue s'est produite lors de l'écriture du fichier : {e}")

# --- Exemple d'exécution (pour le test) ---
if __name__ == "__main__":
    app = ctk.CTk()
    app.title("Crédits Clients")
    app.geometry("850x500")

    app.grid_rowconfigure(0, weight=1)
    app.grid_columnconfigure(0, weight=1)

    frame = PageClientCrédit(app)

    app.mainloop()