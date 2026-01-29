import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog
import psycopg2
import json
from PIL import Image, ImageTk
import os
import shutil

# --- IMPORTATIONS DES PAGES ---
from pages.page_unite import PageUniteToplevel # Importation nécessaire pour le double-clic

try:
    from page_infoArticle import PageInfoArticle
except ImportError:
    class PageInfoArticle(ctk.CTkFrame):
        def __init__(self, master, db_conn=None, session_data=None, initial_idarticle=None):
            super().__init__(master)
            self.pack(fill="both", expand=True)
            ctk.CTkLabel(self, text=f"Erreur d'importation: PageInfoArticle ID: {initial_idarticle}").pack(pady=20)


class PageArticle(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.selected_article = None
        self.photo_label = None
        self.magasins_dict = {} 
        self.toplevel_unite = None # Pour garder une trace de la fenêtre ouverte
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(1, weight=1)
        
        self.create_widgets()
        self.load_categories()
        self.load_magasins()
        self.load_articles()
    
    def connect_db(self):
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

    def load_magasins(self):
        """Charge les magasins depuis tb_magasin"""
        conn = self.connect_db()
        if not conn: return
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT idmag, designationmag FROM tb_magasin ORDER BY designationmag")
            magasins = cursor.fetchall()
            self.magasins_dict = {m[1]: m[0] for m in magasins}
            mag_names = list(self.magasins_dict.keys())
            if mag_names:
                self.combo_magasin.configure(values=mag_names)
                self.combo_magasin.set(mag_names[0])
            cursor.close()
            conn.close()
        except Exception as err:
            print(f"Erreur magasins: {err}")

    def create_widgets(self):
        """Création de l'interface utilisateur"""
        form_frame = ctk.CTkFrame(self)
        form_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        form_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(form_frame, text="Désignation:").grid(row=0, column=0, padx=5, pady=2, sticky="w")
        self.entry_designation = ctk.CTkEntry(form_frame)
        self.entry_designation.grid(row=0, column=1, padx=5, pady=2, sticky="ew")
        
        ctk.CTkLabel(form_frame, text="Catégorie:").grid(row=1, column=0, padx=5, pady=2, sticky="w")
        self.combo_categorie = ctk.CTkComboBox(form_frame, state="readonly")
        self.combo_categorie.grid(row=1, column=1, padx=5, pady=2, sticky="ew")

        ctk.CTkLabel(form_frame, text="Magasin:").grid(row=2, column=0, padx=5, pady=2, sticky="w")
        self.combo_magasin = ctk.CTkComboBox(form_frame, state="readonly")
        self.combo_magasin.grid(row=2, column=1, padx=5, pady=2, sticky="ew")
        
        ctk.CTkLabel(form_frame, text="Alerte:").grid(row=3, column=0, padx=5, pady=2, sticky="w")
        self.entry_alert = ctk.CTkEntry(form_frame)
        self.entry_alert.insert(0, "0")
        self.entry_alert.grid(row=3, column=1, padx=5, pady=2, sticky="ew")

        ctk.CTkLabel(form_frame, text="Alerte Dépôt:").grid(row=4, column=0, padx=5, pady=2, sticky="w")
        self.entry_alert_depot = ctk.CTkEntry(form_frame)
        self.entry_alert_depot.insert(0, "0")
        self.entry_alert_depot.grid(row=4, column=1, padx=5, pady=2, sticky="ew")
        
        btn_frame = ctk.CTkFrame(form_frame)
        btn_frame.grid(row=5, column=0, columnspan=2, pady=10)
        
        self.btn_ajouter = ctk.CTkButton(btn_frame, text="Ajouter", command=self.ajouter_article, width=100)
        self.btn_ajouter.pack(side="left", padx=5)
        self.btn_modifier = ctk.CTkButton(btn_frame, text="Modifier", command=self.modifier_article, width=100)
        self.btn_modifier.pack(side="left", padx=5)
        self.btn_supprimer = ctk.CTkButton(btn_frame, text="Supprimer", command=self.supprimer_article, width=100, fg_color="red")
        self.btn_supprimer.pack(side="left", padx=5)
        self.btn_nettoyer = ctk.CTkButton(btn_frame, text="Nettoyer", command=self.nettoyer_formulaire, width=100)
        self.btn_nettoyer.pack(side="left", padx=5)
        
        # --- CADRE PHOTO ---
        photo_container = ctk.CTkFrame(self)
        photo_container.grid(row=0, column=1, padx=10, pady=10, sticky="ne")
        
        photo_frame = ctk.CTkFrame(photo_container, width=270, height=270)
        photo_frame.pack(padx=0, pady=0)
        photo_frame.grid_propagate(False)
        
        self.photo_label = ctk.CTkLabel(photo_frame, text="", width=250, height=250, fg_color="gray25", corner_radius=10)
        self.photo_label.pack(padx=10, pady=10)
        
        # --- BOUTON AJOUT PHOTO ---
        self.btn_ajout_photo = ctk.CTkButton(
            photo_container, 
            text="Ajout Photo", 
            command=self.ajouter_photo,
            width=270,
            height=35
        )
        self.btn_ajout_photo.pack(pady=(5, 0))
        
        tree_frame = ctk.CTkFrame(self)
        tree_frame.grid(row=1, column=0, columnspan=2, padx=10, pady=10, sticky="nsew")
        
        self.tree = ttk.Treeview(tree_frame, columns=("ID", "Désignation", "Catégorie", "Magasin", "Alerte", "Alerte Dépôt"), show="headings")
        self.tree.heading("ID", text="ID")
        self.tree.heading("Désignation", text="Désignation")
        self.tree.heading("Catégorie", text="Catégorie")
        self.tree.heading("Magasin", text="Magasin")
        self.tree.heading("Alerte", text="Alerte")
        self.tree.heading("Alerte Dépôt", text="Alerte Dépôt")
        
        for col in ["ID", "Alerte", "Alerte Dépôt"]: 
            self.tree.column(col, width=80, anchor="center")
        
        self.tree.grid(row=0, column=0, sticky="nsew")
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

        # --- LIAISONS D'ÉVÉNEMENTS ---
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        # Ajout du Double-Clic pour ouvrir les unités
        self.tree.bind("<Double-1>", self.ouvrir_gestion_unites)

    def ajouter_photo(self):
        """Permet d'ajouter ou remplacer la photo d'un article"""
        if not self.selected_article:
            messagebox.showwarning("Attention", "Veuillez sélectionner un article d'abord.")
            return
        
        # Ouvrir la boîte de dialogue pour choisir une image
        file_path = filedialog.askopenfilename(
            title="Sélectionner une photo",
            filetypes=[
                ("Images", "*.jpg *.jpeg *.png *.gif *.bmp"),
                ("Tous les fichiers", "*.*")
            ]
        )
        
        if not file_path:
            return  # L'utilisateur a annulé
        
        try:
            # Déterminer le dossier PhotoArticle
            script_dir = os.path.dirname(os.path.abspath(__file__))
            base_dir = os.path.dirname(script_dir)
            photo_folder = os.path.join(base_dir, "PhotoArticle")
            
            # Créer le dossier s'il n'existe pas
            if not os.path.exists(photo_folder):
                os.makedirs(photo_folder)
            
            # Obtenir l'extension du fichier source
            _, ext = os.path.splitext(file_path)
            
            # Supprimer d'abord toute photo existante pour cet article
            photo_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp']
            for old_ext in photo_extensions:
                old_photo = os.path.join(photo_folder, f"{self.selected_article}{old_ext}")
                if os.path.exists(old_photo):
                    os.remove(old_photo)
            
            # Copier la nouvelle photo avec le nom de l'article
            dest_path = os.path.join(photo_folder, f"{self.selected_article}{ext}")
            shutil.copy2(file_path, dest_path)
            
            # Recharger la photo
            self.load_photo(self.selected_article)
            
            messagebox.showinfo("Succès", "Photo ajoutée avec succès!")
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'ajouter la photo: {str(e)}")

    def ouvrir_gestion_unites(self, event):
        """Ouvre la fenêtre Toplevel de gestion des unités pour l'article sélectionné"""
        selection = self.tree.selection()
        if not selection:
            return

        item = self.tree.item(selection[0])
        id_article = item['values'][0] # L'ID est la première colonne

        if id_article:
            # Vérifier si la fenêtre est déjà ouverte pour éviter les doublons
            if self.toplevel_unite is None or not self.toplevel_unite.winfo_exists():
                self.toplevel_unite = PageUniteToplevel(self, id_article)
                self.toplevel_unite.focus()
            else:
                # Si déjà ouverte, on la ramène au premier plan
                self.toplevel_unite.focus()

    def load_articles(self):
        conn = self.connect_db()
        if not conn: return
        try:
            for item in self.tree.get_children(): 
                self.tree.delete(item)
            cursor = conn.cursor()
            query = """
                SELECT a.idarticle, a.designation, c.designationcat, m.designationmag, a.alert, a.alertdepot
                FROM tb_article a
                LEFT JOIN tb_categoriearticle c ON a.idca = c.idca
                LEFT JOIN tb_magasin m ON a.idmag = m.idmag
                WHERE a.deleted = 0 ORDER BY a.designation
            """
            cursor.execute(query)
            for article in cursor.fetchall():
                self.tree.insert("", "end", values=article)
            cursor.close()
            conn.close()
        except Exception as err:
            messagebox.showerror("Erreur", f"Chargement articles: {err}")

    def on_select(self, event):
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            v = item['values']
            self.selected_article = v[0]
            self.entry_designation.delete(0, 'end')
            self.entry_designation.insert(0, v[1])
            self.combo_categorie.set(v[2] if v[2] else "")
            self.combo_magasin.set(v[3] if v[3] else "")
            self.entry_alert.delete(0, 'end')
            self.entry_alert.insert(0, v[4])
            self.entry_alert_depot.delete(0, 'end')
            self.entry_alert_depot.insert(0, v[5])
            self.load_photo(self.selected_article)

    def ajouter_article(self):
        designation = self.entry_designation.get().strip()
        idca = self.categories_dict.get(self.combo_categorie.get())
        idmag = self.magasins_dict.get(self.combo_magasin.get())
        try:
            alert = int(self.entry_alert.get())
            alertdepot = int(self.entry_alert_depot.get())
        except ValueError:
            messagebox.showerror("Erreur", "Les alertes doivent être des nombres.")
            return

        conn = self.connect_db()
        if conn:
            try:
                cursor = conn.cursor()
                query = """INSERT INTO tb_article (designation, idca, idmag, alert, alertdepot, deleted) 
                           VALUES (%s, %s, %s, %s, %s, 0)"""
                cursor.execute(query, (designation, idca, idmag, alert, alertdepot))
                conn.commit()
                self.nettoyer_formulaire()
                self.load_articles()
            except Exception as e:
                messagebox.showerror("Erreur", str(e))
            finally: 
                conn.close()

    def modifier_article(self):
        if not self.selected_article: 
            return
        idca = self.categories_dict.get(self.combo_categorie.get())
        idmag = self.magasins_dict.get(self.combo_magasin.get())
        try:
            alert = int(self.entry_alert.get())
            alertdepot = int(self.entry_alert_depot.get())
            designation = self.entry_designation.get().strip()
        except ValueError: 
            return

        conn = self.connect_db()
        if conn:
            try:
                cursor = conn.cursor()
                query = """UPDATE tb_article SET designation=%s, idca=%s, idmag=%s, alert=%s, alertdepot=%s 
                           WHERE idarticle=%s"""
                cursor.execute(query, (designation, idca, idmag, alert, alertdepot, self.selected_article))
                conn.commit()
                self.load_articles()
                messagebox.showinfo("Succès", "Article modifié")
            except Exception as e:
                messagebox.showerror("Erreur", str(e))
            finally: 
                conn.close()

    def nettoyer_formulaire(self):
        self.entry_designation.delete(0, 'end')
        self.entry_alert.delete(0, 'end')
        self.entry_alert.insert(0, "0")
        self.entry_alert_depot.delete(0, 'end')
        self.entry_alert_depot.insert(0, "0")
        self.selected_article = None
        self.clear_photo()

    def load_photo(self, idarticle):
        """Charge la photo de l'article si elle existe, sinon laisse le cadre vide"""
        if not idarticle:
            self.clear_photo()
            return
            
        script_dir = os.path.dirname(os.path.abspath(__file__))
        base_dir = os.path.dirname(script_dir)
        photo_folder = os.path.join(base_dir, "PhotoArticle")
        photo_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp']
        photo_path = None
        
        for ext in photo_extensions:
            potential_path = os.path.join(photo_folder, f"{idarticle}{ext}")
            if os.path.exists(potential_path):
                photo_path = potential_path
                break
        
        if photo_path:
            try:
                image = Image.open(photo_path)
                image.thumbnail((250, 250), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(image)
                self.photo_label.configure(image=photo, text="")
                self.photo_label.image = photo 
            except:
                self.clear_photo()
        else:
            # Pas de photo trouvée - le cadre reste vide
            self.clear_photo()

    def clear_photo(self):
        """Efface la photo et laisse le cadre vide"""
        self.photo_label.configure(image=None, text="")
        self.photo_label.image = None
        
    def load_categories(self):
        conn = self.connect_db()
        if not conn: 
            return
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT idca, designationcat FROM tb_categoriearticle ORDER BY designationcat")
            categories = cursor.fetchall()
            self.categories_dict = {cat[1]: cat[0] for cat in categories}
            if categories: 
                self.combo_categorie.configure(values=list(self.categories_dict.keys()))
            conn.close()
        except: 
            pass
    
    def supprimer_article(self):
        if not self.selected_article: 
            return
        if messagebox.askyesno("Confirmation", "Supprimer cet article ?"):
            conn = self.connect_db()
            if conn:
                cursor = conn.cursor()
                cursor.execute("UPDATE tb_article SET deleted = 1 WHERE idarticle = %s", (self.selected_article,))
                conn.commit()
                conn.close()
                self.load_articles()
                self.nettoyer_formulaire()

if __name__ == "__main__":
    root = ctk.CTk()
    root.geometry("1100x750")
    page = PageArticle(root)
    page.pack(fill="both", expand=True)
    root.mainloop()