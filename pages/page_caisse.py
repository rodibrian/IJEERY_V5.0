import customtkinter as ctk
import tkinter as tk
from tkinter import ttk
from tkcalendar import DateEntry
from tkinter import messagebox
import psycopg2
from datetime import datetime
import json
import os

# Imports ReportLab pour le PDF
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

class DatabaseManager:
    def __init__(self):
        self.db_params = self._load_db_config()

    def _load_db_config(self):
        try:
            with open('config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config['database']
        except Exception:
            return None
    
    def get_connection(self):
        if not self.db_params: return None
        try:
            return psycopg2.connect(**self.db_params)
        except Exception as e:
            print(f"Erreur connexion: {e}")
            return None

class PageCaisse(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master)
        self.configure(fg_color="#f5f5f5")

        self.db_manager = DatabaseManager()
        self.conn = self.db_manager.get_connection()
        self.modes_paiement_dict = {"Tous": None}
        self.donnees_pour_pdf = []
        
        self.total_enc_periode = 0
        self.total_dec_periode = 0

        if self.conn:
            self.cursor = self.conn.cursor()
        else:
            messagebox.showerror("Erreur", "Connexion impossible.")
            return

        # ---- UI TOP (Filtres) ----
        self.frame_top = ctk.CTkFrame(self, fg_color="#f5f5f5")
        self.frame_top.pack(pady=10, fill="x", padx=10)

        self.label_solde_global = ctk.CTkLabel(self.frame_top, text="Solde de caisse : 0 Ar", text_color="#000", font=("Arial", 18, "bold"))
        self.label_solde_global.pack(side="left", padx=20)

        self.frame_filtre = ctk.CTkFrame(self.frame_top, fg_color="#f5f5f5")
        self.frame_filtre.pack(side="left", padx=20)

        self.entry_debut = DateEntry(self.frame_filtre, width=12, background='darkblue', date_pattern='dd/mm/yyyy')
        self.entry_debut.pack(side="left", padx=5)
        self.entry_fin = DateEntry(self.frame_filtre, width=12, background='darkblue', date_pattern='dd/mm/yyyy')
        self.entry_fin.pack(side="left", padx=5)

        # ComboBox Mode de Paiement
        self.combo_mode = ctk.CTkComboBox(self.frame_filtre, values=["Tous"], width=130)
        self.combo_mode.pack(side="left", padx=5)
        self.combo_mode.set("Tous")

        # NOUVEAU : ComboBox Documents
        self.combo_doc = ctk.CTkComboBox(
            self.frame_filtre, 
            values=["Tous", "Clients", "Avoir", "Fournisseurs", "Personnel", "Divers"], 
            width=130,
            command=self.appliquer_filtres
        )
        self.combo_doc.pack(side="left", padx=5)
        self.combo_doc.set("Tous")

        ctk.CTkButton(self.frame_filtre, text="Valider", width=80, fg_color="#28a745", command=self.appliquer_filtres).pack(side="left", padx=5)
        ctk.CTkButton(self.frame_filtre, text="Imprimer PDF", width=100, fg_color="#17a2b8", command=self.generer_pdf).pack(side="left", padx=5)

        # ---- TREEVIEW ----
        self.colonnes = ("Date", "Référence", "Description", "Encaissement", "Décaissement", "Mode", "Utilisateur")
        self.frame_tree = ctk.CTkFrame(self)
        self.frame_tree.pack(fill="both", expand=True, padx=10, pady=5)

        self.tree = ttk.Treeview(self.frame_tree, columns=self.colonnes, show="headings")
        for col in self.colonnes:
            self.tree.heading(col, text=col)
            self.tree.column(col, anchor="center", width=110)
        self.tree.column("Description", width=250, anchor="w")

        self.scrollbar_y = ttk.Scrollbar(self.frame_tree, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scrollbar_y.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.scrollbar_y.grid(row=0, column=1, sticky="ns")
        self.frame_tree.grid_rowconfigure(0, weight=1)
        self.frame_tree.grid_columnconfigure(0, weight=1)

        # ---- BOTTOM (Totaux et Boutons d'action) ----
        self.frame_bottom_container = ctk.CTkFrame(self, fg_color="#f5f5f5")
        self.frame_bottom_container.pack(pady=10, fill="x", padx=10, side="bottom")

        # Totaux à gauche
        self.frame_totaux = ctk.CTkFrame(self.frame_bottom_container, fg_color="#f5f5f5")
        self.frame_totaux.pack(side="left", fill="y")

        self.label_total_enc = ctk.CTkLabel(self.frame_totaux, text="Total Enc: 0 Ar", font=("Arial", 13, "bold"))
        self.label_total_enc.grid(row=0, column=0, padx=20, sticky='w')
        self.label_total_dec = ctk.CTkLabel(self.frame_totaux, text="Total Déc: 0 Ar", font=("Arial", 13, "bold"))
        self.label_total_dec.grid(row=1, column=0, padx=20, sticky='w')

        # Boutons à droite
        self.frame_actions = ctk.CTkFrame(self.frame_bottom_container, fg_color="#f5f5f5")
        self.frame_actions.pack(side="right", fill="y", padx=20)

        self.btn_encaissement = ctk.CTkButton(
            self.frame_actions, text="+ Encaissement", fg_color="#28a745", 
            hover_color="#218838", width=150, command=self.open_page_encaissement
        )
        self.btn_encaissement.pack(side="left", padx=5)

        self.btn_decaissement = ctk.CTkButton(
            self.frame_actions, text="- Décaissement", fg_color="#dc3545", 
            hover_color="#c82333", width=150, command=self.open_page_decaissement
        )
        self.btn_decaissement.pack(side="left", padx=5)

        self.charger_modes_paiement()
        self.appliquer_filtres()

    def format_montant(self, v):
        return f"{v:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")

    def charger_modes_paiement(self):
        try:
            self.cursor.execute("SELECT idmode, modedepaiement FROM tb_modepaiement ORDER BY modedepaiement")
            rows = self.cursor.fetchall()
            noms = ["Tous"]
            for r in rows:
                self.modes_paiement_dict[r[1]] = r[0]
                noms.append(r[1])
            self.combo_mode.configure(values=noms)
        except: pass

    def appliquer_filtres(self, _=None):
        mode_id = self.modes_paiement_dict.get(self.combo_mode.get())
        type_doc = self.combo_doc.get()
        self.charger_donnees(self.entry_debut.get_date(), self.entry_fin.get_date(), mode_id, type_doc)

    def charger_donnees(self, date_d, date_f, mode_id=None, type_doc="Tous"):
        if not self.conn: return
        d_str, f_str = date_d.strftime('%Y-%m-%d'), date_f.strftime('%Y-%m-%d')

        for item in self.tree.get_children(): self.tree.delete(item)
        all_ops = []

        sql_mode = " AND t1.idmode = %s" if mode_id else ""
        
        # Logique de filtrage par Document (Référence)
        sql_ref = ""
        if type_doc == "Clients":
            sql_ref = " AND t1.refpmt ILIKE '%%PMTC%%'"
        elif type_doc == "Avoir":
            sql_ref = " AND t1.refpmt ILIKE '%%AV%%'" 
        elif type_doc == "Fournisseurs":
            sql_ref = " AND t1.refpmt ILIKE '%%PMTF%%'"
        elif type_doc == "Personnel":
            sql_ref = " AND (t1.refpmt ILIKE '%%AVQ%%' OR t1.refpmt ILIKE '%%AVS%%' OR t1.refpmt ILIKE '%%SAL%%')"
        elif type_doc == "Divers":
            sql_ref = " AND (t1.refpmt ILIKE '%%ENC%%' OR t1.refpmt ILIKE '%%DEC%%')"

        try:
            # 1. Tables standards (refpmt)
            tables_avec_refpmt = ["tb_pmtfacture", "tb_pmtcom", "tb_encaissement", "tb_decaissement", 
                              "tb_avancepers", "tb_avancespecpers", "tb_pmtsalaire", "tb_pmtcredit"]

            for table in tables_avec_refpmt:
                query = f"""
                    SELECT t1.datepmt::date, t1.refpmt, t1.observation, t1.mtpaye, t1.idtypeoperation, 
                        COALESCE(t2.modedepaiement, 'Inconnu'), COALESCE(t3.username, 'Système')
                    FROM {table} t1
                    LEFT JOIN tb_modepaiement t2 ON t1.idmode = t2.idmode
                    LEFT JOIN tb_users t3 ON t1.iduser = t3.iduser
                    WHERE t1.datepmt::date BETWEEN %s AND %s AND t1.id_banque IS NULL {sql_mode} {sql_ref}
                """
                params = [d_str, f_str] + ([mode_id] if mode_id else [])
                self.cursor.execute(query, params)
                all_ops.extend(self.cursor.fetchall())

            # 2. tb_pmtavoir (utilise refavoir) - On filtre manuellement ou via SQL
            if type_doc in ["Tous", "Avoir"]:
                query_avoir = f"""
                    SELECT t1.datepmt::date, t1.refavoir, t1.observation, t1.mtpaye, t1.idtypeoperation, 
                        COALESCE(t2.modedepaiement, 'Inconnu'), COALESCE(t3.username, 'Système')
                    FROM tb_pmtavoir t1
                    LEFT JOIN tb_modepaiement t2 ON t1.idmode = t2.idmode
                    LEFT JOIN tb_users t3 ON t1.iduser = t3.iduser
                    WHERE t1.datepmt::date BETWEEN %s AND %s AND t1.id_banque IS NULL {sql_mode}
                """
                params_avoir = [d_str, f_str] + ([mode_id] if mode_id else [])
                self.cursor.execute(query_avoir, params_avoir)
                all_ops.extend(self.cursor.fetchall())

            # 3. Transferts
            if (not mode_id or mode_id == 1) and type_doc == "Tous": 
                query_transfert = """
                    SELECT t1.datepmt::date, t1.refpmt, t1.observation, t1.mtpaye, t1.idtypeoperation, 
                        COALESCE(t2.modedepaiement, 'Espèces'), COALESCE(t3.username, 'admin')
                    FROM tb_transfertcaisse t1
                    LEFT JOIN tb_modepaiement t2 ON t1.idmode = t2.idmode
                    LEFT JOIN tb_users t3 ON t1.iduser = t3.iduser
                    WHERE t1.datepmt::date BETWEEN %s AND %s
                """
                self.cursor.execute(query_transfert, [d_str, f_str])
                all_ops.extend(self.cursor.fetchall())

            all_ops.sort(key=lambda x: x[0], reverse=True)
            self.donnees_pour_pdf = []
            self.total_enc_periode = 0
            self.total_dec_periode = 0

            for r in all_ops:
                dt, ref, obs, mt, typ, mod, usr = r
                enc = float(mt) if typ == 1 else 0
                dec = float(mt) if typ == 2 else 0
                self.total_enc_periode += enc
                self.total_dec_periode += dec
        
                vals = (dt.strftime("%d/%m/%Y"), str(ref), str(obs), 
                    self.format_montant(enc) if enc else "", 
                    self.format_montant(dec) if dec else "", 
                    mod, usr)
                self.tree.insert("", "end", values=vals)
                self.donnees_pour_pdf.append(list(vals))

            self.label_total_enc.configure(text=f"Total Encaissement: {self.format_montant(self.total_enc_periode)} Ar")
            self.label_total_dec.configure(text=f"Total Décaissement: {self.format_montant(self.total_dec_periode)} Ar")
            self.update_solde_global()
    
        except Exception as e:
            print(f"Erreur lors du chargement des données: {e}")

    def update_solde_global(self):
        try:
            self.cursor.execute("""
                SELECT SUM(CASE WHEN idtypeoperation = 1 THEN mtpaye ELSE -mtpaye END) 
                FROM (
                    SELECT idtypeoperation, mtpaye FROM tb_pmtfacture WHERE id_banque IS NULL
                    UNION ALL SELECT idtypeoperation, mtpaye FROM tb_pmtcom WHERE id_banque IS NULL
                    UNION ALL SELECT idtypeoperation, mtpaye FROM tb_encaissement WHERE id_banque IS NULL
                    UNION ALL SELECT idtypeoperation, mtpaye FROM tb_decaissement WHERE id_banque IS NULL
                    UNION ALL SELECT idtypeoperation, mtpaye FROM tb_avancepers WHERE id_banque IS NULL
                    UNION ALL SELECT idtypeoperation, mtpaye FROM tb_avancespecpers WHERE id_banque IS NULL
                    UNION ALL SELECT idtypeoperation, mtpaye FROM tb_pmtsalaire WHERE id_banque IS NULL
                    UNION ALL SELECT idtypeoperation, mtpaye FROM tb_transfertcaisse
                    UNION ALL SELECT idtypeoperation, mtpaye FROM tb_pmtavoir WHERE id_banque IS NULL
                ) as total
            """)
            res = self.cursor.fetchone()
            solde = res[0] if res and res[0] else 0
            self.label_solde_global.configure(text=f"Solde de caisse : {self.format_montant(solde)} Ar")
        except: pass

    def generer_pdf(self):
        if not self.donnees_pour_pdf:
            messagebox.showwarning("Vide", "Aucune donnée à imprimer.")
            return

        # 1. Récupération des infos société
        infos_societe = {"nom": "", "adresse": "", "ville": "", "contact": ""}
        try:
            self.cursor.execute("SELECT nomsociete, adressesociete, villesociete, contactsociete FROM tb_infosociete LIMIT 1")
            res = self.cursor.fetchone()
            if res:
                infos_societe = {
                    "nom": res[0],
                    "adresse": res[1],
                    "ville": res[2],
                    "contact": res[3]
                }
        except Exception as e:
            print(f"Erreur recup infos societe: {e}")

        nom_fichier = f"Etat_Caisse_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        
        try:
            doc = SimpleDocTemplate(nom_fichier, pagesize=landscape(A4), rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
            elements = []
            styles = getSampleStyleSheet()
            
            # Style personnalisé pour l'en-tête société
            style_societe_nom = ParagraphStyle('SocieteNom', parent=styles['Normal'], fontSize=14, leading=16, fontName='Helvetica-Bold')
            style_societe_details = ParagraphStyle('SocieteDetails', parent=styles['Normal'], fontSize=10, leading=12)

            # ---- AJOUT DES INFOS SOCIÉTÉ ----
            if infos_societe["nom"]:
                elements.append(Paragraph(infos_societe["nom"].upper(), style_societe_nom))
                elements.append(Paragraph(f"{infos_societe['adresse']}", style_societe_details))
                elements.append(Paragraph(f"{infos_societe['ville']}", style_societe_details))
                elements.append(Paragraph(f"Contact : {infos_societe['contact']}", style_societe_details))
            
            elements.append(Spacer(1, 20))
            
            # Titre du document
            elements.append(Paragraph(f"<b>ETAT DE CAISSE - {self.combo_mode.get()} ({self.combo_doc.get()})</b>", styles['Title']))
            elements.append(Paragraph(f"Période du {self.entry_debut.get()} au {self.entry_fin.get()}", styles['Normal']))
            elements.append(Spacer(1, 15))

            # Construction de la table (votre code existant)
            data = [self.colonnes]
            data.extend(self.donnees_pour_pdf)
            solde_periode = self.total_enc_periode - self.total_dec_periode
            data.append(["", "", "TOTAL CUMULÉ", self.format_montant(self.total_enc_periode), self.format_montant(self.total_dec_periode), "", ""])
            data.append(["", "", "SOLDE DE LA PÉRIODE", "", self.format_montant(solde_periode), "", ""])

            t = Table(data, repeatRows=1, colWidths=[70, 80, 220, 100, 100, 80, 80])
            style_list = [
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('ALIGN', (2, 0), (2, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('GRID', (0, 0), (-1, -3), 0.5, colors.black),
                ('BACKGROUND', (0, -2), (-1, -1), colors.lightgrey),
                ('FONTNAME', (0, -2), (-1, -1), 'Helvetica-Bold'),
                ('GRID', (2, -2), (4, -1), 1, colors.black),
                ('ALIGN', (3, -2), (4, -1), 'RIGHT'),
            ]
            t.setStyle(TableStyle(style_list))
            elements.append(t)
            
            elements.append(Spacer(1, 30))
            elements.append(Paragraph(f"Edité le : {datetime.now().strftime('%d/%m/%Y %H:%M')}", styles['Italic']))
            
            doc.build(elements)
            os.startfile(nom_fichier)
            
        except Exception as e:
            messagebox.showerror("Erreur PDF", f"Détails : {e}")

    def open_page_decaissement(self):
        try:
            from page_decaissement import PageDecaissement
        except ImportError:
            from pages.page_decaissement import PageDecaissement
    
        # Passez le username ici (à récupérer de votre système d'authentification)
        win = PageDecaissement(self.master, username="VotreUsername")
        self.master.wait_window(win)
        self.appliquer_filtres()

    def open_page_encaissement(self):
        try:
            from page_encaissement import PageEncaissement
        except ImportError:
            from pages.page_encaissement import PageEncaissement
    
        # Passez le username ici
        win = PageEncaissement(self.master, username="VotreUsername")
        self.master.wait_window(win)
        self.appliquer_filtres()

if __name__ == "__main__":
    app = ctk.CTk()
    app.title("Gestion Caisse")
    app.geometry("1150x700")
    PageCaisse(app).pack(fill="both", expand=True)
    app.mainloop()