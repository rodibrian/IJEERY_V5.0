import customtkinter as ctk
from tkinter import messagebox
import psycopg2
import json
from datetime import datetime
import traceback
import tempfile
import os
import subprocess
from tkcalendar import DateEntry # Nécessite pip install tkcalendar

# --- BIBLIOTHÈQUES POUR LE PDF ---
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import mm
from reportlab.lib.units import mm
try:
    from num2words import num2words
except ImportError:
    num2words = None

class PagePmtFacture(ctk.CTkToplevel):
    def __init__(self, master, paiement_data, iduser=None):
        super().__init__(master)
        self.data = paiement_data
        self.id_facture = self.data.get('id_facture')
        self.refvente = self.data.get('refvente', 'N/A')
        self.montant_total_str = self.data.get('montant_total', '0,00')
        self.client = self.data.get('client', 'Client Inconnu')
        self.iduser = iduser if iduser is not None else 1

        try:
            montant_nettoyé = str(self.montant_total_str).replace(' ', '').replace(',', '.')
            self.montant_total_float = float(montant_nettoyé)
        except ValueError:
            self.montant_total_float = 0.0

        self.title(f"Paiement Facture N° {self.refvente}")
        self.geometry("600x550")
        self.grab_set()
        self.focus_set()
        self._construire_interface()

    def _construire_interface(self):
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        ctk.CTkLabel(main_frame, text="GESTION DU PAIEMENT", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(0, 20))
        
        info_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        info_frame.pack(fill="x", pady=10, padx=10)
        ctk.CTkLabel(info_frame, text=f"Facture N°: {self.refvente}", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        ctk.CTkLabel(info_frame, text=f"Client: {self.client}").pack(anchor="w")
        ctk.CTkLabel(info_frame, text=f"Montant Total: {self.montant_total_str} Ar", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", pady=10)

        saisie_frame = ctk.CTkFrame(main_frame)
        saisie_frame.pack(fill="x", pady=10, padx=10)
        ctk.CTkLabel(saisie_frame, text="Montant Reçu :").grid(row=0, column=0, padx=10, pady=10)
        self.entry_montant = ctk.CTkEntry(saisie_frame, width=200)
        self.entry_montant.grid(row=0, column=1, padx=10, pady=10)
        self.entry_montant.insert(0, self.montant_total_str)
        
        # Ligne 2 : Mode de paiement
        ctk.CTkLabel(saisie_frame, text="Mode de paiement :").grid(row=1, column=0, padx=10, pady=10, sticky="w")
        modes = self.charger_modes_paiement()
        self.option_mode_pmt = ctk.CTkOptionMenu(
            saisie_frame, 
            values=modes, 
            width=150,
            command=self._verifier_mode_credit # Appelé à chaque changement
        )
        self.option_mode_pmt.grid(row=1, column=1, padx=10, pady=10, sticky="w")

        # Ligne 2 (Droite) : Échéance
        ctk.CTkLabel(saisie_frame, text="Échéance :").grid(row=1, column=2, padx=10, pady=10, sticky="w")
        
        # Utilisation de DateEntry (TK) encapsulé pour le style
        self.cal_echeance = DateEntry(
            saisie_frame, 
            width=15, 
            background='darkblue', 
            foreground='white', 
            borderwidth=2, 
            locale='fr_FR',
            date_pattern='dd/mm/yyyy'
        )
        self.cal_echeance.grid(row=1, column=3, padx=10, pady=10, sticky="w")
        
        # Désactiver par défaut au démarrage
        self._verifier_mode_credit(self.option_mode_pmt.get())

        btns_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        btns_frame.pack(fill="x", pady=20)
        ctk.CTkButton(btns_frame, text="Valider & Imprimer PDF", fg_color="#2e7d32", command=self.valider_paiement).pack(side="left", padx=10, expand=True)
        ctk.CTkButton(btns_frame, text="Annuler", fg_color="#d32f2f", command=self.destroy).pack(side="left", padx=10, expand=True)

    def connect_db(self):
        try:
            with open('config.json') as f:
                config = json.load(f)
            return psycopg2.connect(**config['database'])
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur de connexion : {e}")
            return None

    def charger_modes_paiement(self):
        conn = self.connect_db()
        if not conn: return ["Espèces"]
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT idmode, modedepaiement FROM tb_modepaiement")
            rows = cursor.fetchall()
            self.liste_modes = {row[1]: row[0] for row in rows}
            return list(self.liste_modes.keys())
        except: return ["Espèces"]
        finally: conn.close()
        
    def _verifier_mode_credit(self, choix):
        """Active ou désactive le calendrier selon le mode choisi"""
        if choix.lower() == "crédit":
            self.cal_echeance.configure(state="normal")
        else:
            self.cal_echeance.configure(state="disabled")

    def valider_paiement(self):
        montant_saisi_str = self.entry_montant.get().replace(' ', '').replace(',', '.')
        nom_mode_pmt = self.option_mode_pmt.get()
        
        # Récupération de la date d'échéance si mode Crédit
        date_echeance = None
        if nom_mode_pmt.lower() == "crédit":
            date_echeance = self.cal_echeance.get_date() # Objet datetime.date

        conn = self.connect_db()
        if not conn: return
        
        try:
            montant_saisi = float(montant_saisi_str)
        except: return

        conn = self.connect_db()
        if not conn: return

        try:
            cursor = conn.cursor()

            # 1. Infos Société
            cursor.execute("SELECT nomsociete, adressesociete, contactsociete, villesociete FROM tb_infosociete LIMIT 1")
            info_soc = cursor.fetchone()
            
            # 2. Récupérer l'idclient depuis tb_vente
            cursor.execute("SELECT idclient FROM tb_vente WHERE refvente = %s", (self.refvente,))
            res_vente = cursor.fetchone()
            idclient = res_vente[0] if res_vente else None
            
            # 3. Infos Client
            cursor.execute("SELECT nomcli FROM tb_client WHERE nomcli = %s", (self.client,))
            res_client = cursor.fetchone()
            client = res_client[0] if res_client else "Inconnu"
            
            # 4. Nom de l'utilisateur
            cursor.execute("SELECT username FROM tb_users WHERE iduser = %s", (self.iduser,))
            res_user = cursor.fetchone()
            username = res_user[0] if res_user else "Inconnu"

            # 5. Requête avec JOINS et CALCUL du montant (qtvente * prixunit)
            query_articles = """
                SELECT 
                    u.codearticle, 
                    a.designation, 
                    u.designationunite, 
                    vd.qtvente, 
                    vd.prixunit, 
                    (vd.qtvente * vd.prixunit) as montant_calcule
                FROM tb_ventedetail vd
                JOIN tb_vente v ON v.id = vd.idvente
                JOIN tb_article a ON a.idarticle = vd.idarticle
                LEFT JOIN tb_unite u ON u.idunite = vd.idunite
                WHERE v.refvente = %s
            """
            cursor.execute(query_articles, (self.refvente,))
            articles = cursor.fetchall()

            # 6. Enregistrement du paiement avec dateecheance ET idclient
            cursor.execute("SELECT COALESCE(MAX(id),0)+1 FROM tb_pmtfacture")
            next_id = cursor.fetchone()[0]
            refpmt = f"{datetime.now().year}-PMTC-{next_id:06d}"
            
            # Récupération de l'ID du mode de paiement sélectionné
            id_mode_selectionne = self.liste_modes.get(nom_mode_pmt, 1)

            query_pmt = """
                INSERT INTO tb_pmtfacture (
                    refvente, mtpaye, datepmt, idmode, iduser, observation, refpmt, dateecheance, idclient
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            params_pmt = (
                self.refvente, 
                montant_saisi, 
                datetime.now(), 
                id_mode_selectionne, 
                self.iduser, 
                f"PMT {self.refvente} - {self.client}", 
                refpmt,
                date_echeance,
                idclient
            )
            cursor.execute(query_pmt, params_pmt)

            # --- AJOUT : MISE À JOUR DE TB_VENTE ---
            query_update_vente = """
                UPDATE tb_vente 
                SET idmode = %s 
                WHERE refvente = %s
            """
            cursor.execute(query_update_vente, (id_mode_selectionne, self.refvente))
            # ---------------------------------------
            
            conn.commit()
            
            # 7. Génération PDF (après l'insertion pour avoir toutes les données)
            self._generer_ticket_pdf(info_soc, username, articles, montant_saisi, nom_mode_pmt, refpmt, date_echeance)
            self.destroy()

        except Exception as e:
            conn.rollback()
            messagebox.showerror("Erreur SQL", f"Détails : {e}")
            traceback.print_exc()
        finally:
            conn.close()

    def _generer_ticket_pdf(self, societe, username, articles, montant, mode_nom, refpmt, date_echeance=None):
        try:
            fd, path = tempfile.mkstemp(prefix='ticket_', suffix='.pdf')
            os.close(fd)

            total_height = (120 + (len(articles) * 10)) * mm
            c = canvas.Canvas(path, pagesize=(80*mm, total_height))
            y = total_height - 10*mm

            # En-tête Société
            c.setFont("Helvetica-Bold", 10)
            if societe:
                c.drawCentredString(40*mm, y, str(societe[0]).upper())
                c.setFont("Helvetica", 7)
                y -= 4*mm
                c.drawCentredString(40*mm, y, f"{societe[1]} - {societe[3]}")
                y -= 4*mm
                c.drawCentredString(40*mm, y, f"Contact: {societe[2]}")
            
            y -= 8*mm
            c.setFont("Helvetica-Bold", 9)
            c.drawCentredString(40*mm, y, f"TICKET N°: {refpmt}")
            y -= 5*mm
            c.setFont("Helvetica", 8)
            c.drawString(5*mm, y, f"Facture: {self.refvente}")
            c.drawRightString(75*mm, y, datetime.now().strftime("%d/%m/%Y %H:%M"))

            # Tableau Articles
            y -= 10*mm
            c.setFont("Helvetica-Bold", 7)
            c.drawString(5*mm, y, "Code")
            c.drawString(20*mm, y, "Désig. (Unité)")
            c.drawRightString(48*mm, y, "Qté")
            c.drawRightString(62*mm, y, "P.U")
            c.drawRightString(77*mm, y, "Total")
            y -= 2*mm
            c.line(5*mm, y, 75*mm, y)
            y -= 4*mm

            c.setFont("Helvetica", 6.5)
            for art in articles:
                # art[0]:code, art[1]:desig, art[2]:unite, art[3]:qte, art[4]:pu, art[5]:montant_calcule
                code = str(art[0]) if art[0] else ""
                designation = f"{art[1]} ({art[2]})" if art[2] else str(art[1])
                
                c.drawString(5*mm, y, code[:8])
                c.drawString(20*mm, y, designation[:18])
                c.drawRightString(48*mm, y, str(art[3]))
                c.drawRightString(62*mm, y, f"{art[4]:,.0f}".replace(',', ' '))
                c.drawRightString(77*mm, y, f"{art[5]:,.0f}".replace(',', ' '))
                y -= 4*mm

            # Totaux et Lettres
            y -= 6*mm
            c.line(40*mm, y+5*mm, 75*mm, y+5*mm)
            c.setFont("Helvetica-Bold", 10)
            c.drawString(5*mm, y, "NET À PAYER :")
            c.drawRightString(75*mm, y, f"{montant:,.2f} Ar".replace(',', ' ').replace('.', ','))
            
            # --- MONTANT EN LETTRES ---
            y -= 6*mm
            if num2words:
                c.setFont("Helvetica-Oblique", 6)
                lettres = num2words(montant, lang='fr').upper()
                if len(lettres) > 45:
                    c.drawString(5*mm, y, f"Somme: {lettres[:45]}")
                    y -= 3*mm
                    c.drawString(5*mm, y, f"{lettres[45:]} ARIARY")
                else:
                    c.drawString(5*mm, y, f"Somme: {lettres} ARIARY")

            # --- PIED DE PAGE ET SIGNATURE ---
            y -= 10*mm
            c.setFont("Helvetica", 8)
            c.drawRightString(75*mm, y, f"Mode: {mode_nom}")
            c.setFont("Helvetica-Bold", 8)
            c.drawString(5*mm, y, f"Etabli par: {username}")
            
            # AJOUT CONDITIONNEL POUR LE CRÉDIT
            if mode_nom.lower() == "crédit":
                y -= 8*mm
                c.setFont("Helvetica-Bold", 9)
                c.drawCentredString(40*mm, y, "--- ACCEPTATION DE CREDIT ---")
                
                y -= 5*mm
                c.setFont("Helvetica-Oblique", 7)
                # Ajout de la date d'échéance dans le texte
                texte_acceptation = "Je soussigné accepter de régler cette somme à l'échéance"
                if date_echeance:
                    texte_acceptation += f" : {date_echeance.strftime('%d/%m/%Y')}"
                else:
                    texte_acceptation += "."
                c.drawCentredString(40*mm, y, texte_acceptation)
                
                y -= 12*mm # Espace pour la signature
                c.setFont("Helvetica-Bold", 8)
                c.drawString(45*mm, y, "Signature du client :")
                
                # Petite ligne pour la signature
                c.setDash(1, 1)
                c.line(45*mm, y - 1*mm, 75*mm, y - 1*mm)

            c.showPage()
            c.save()
            
            # Ouverture du fichier
            if os.name == 'nt': os.startfile(path)
            else: subprocess.run(['xdg-open', path])

        except Exception as e:
            messagebox.showerror("Erreur PDF", str(e))