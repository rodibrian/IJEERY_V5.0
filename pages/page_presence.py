import customtkinter as ctk
from tkinter import ttk, messagebox, Toplevel
from datetime import datetime
import psycopg2
import pandas as pd
import os
from tkcalendar import Calendar # Import the Calendar widget
import json
import os
import sys

# Ensure the parent directory is in the Python path for absolute imports
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
    
chemin_bureau = os.path.join(os.path.expanduser("~"), "Desktop")

class DatabaseManager:
    def __init__(self):
        self.db_params = self._load_db_config()
        self.conn = None
        self.cursor = None

    def _load_db_config(self):
        """Loads database configuration from 'config.json'."""
        try:
            # Assurez-vous que le chemin vers config.json est correct
            config_path = os.path.join(parent_dir, 'config.json')
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config['database']
        except FileNotFoundError:
            print("Error: 'config.json' not found.")
            return None
        except KeyError:
            print("Error: 'database' key is missing in 'config.json'.")
            return None
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON in 'config.json': {e}")
            return None
        except UnicodeDecodeError as e:
            print(f"Error: Encoding problem in 'config.json': {e}")
            return None

    def connect(self):
        """Establishes a new database connection."""
        if self.db_params is None:
            print("Cannot connect: Database configuration is missing.")
            return False

        try:
            self.conn = psycopg2.connect(
                host=self.db_params['host'],
                user=self.db_params['user'],
                password=self.db_params['password'],
                database=self.db_params['database'],
                port=self.db_params['port']
            )
            self.cursor = self.conn.cursor()
            print("Connection to the database successful!")
            return True
        except psycopg2.OperationalError as e:
            print(f"Error connecting to the database: {e}")
            self.conn = None
            self.cursor = None
            return False

    def get_connection(self):
        """Returns the database connection if connected, otherwise attempts to connect."""
        if self.conn is None or self.conn.closed:
            if self.connect():
                return self.conn
            else:
                return None
        return self.conn

# We will instantiate the DatabaseManager globally but manage the connection inside the class.
db_manager = DatabaseManager()

# Instantiate DatabaseManager and establish a connection
db_manager = DatabaseManager()
conn = db_manager.get_connection()

if conn is None:
    messagebox.showerror("Erreur de connexion", "Impossible de se connecter à la base de données.")    
    

cursor = conn.cursor()


class PagePresence(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master)
        self.pack(fill="both", expand=True)
        self.liste_personnels = {} # Stores { "Nom Prénom": id_prof }
        self.presence_data_in_tree = {} # Stores { "Nom Prénom": nb_heure } for current Treeview display
        self.calendar_toplevel = None # To keep track of the calendar window

        # --- Date ---
        frame_top = ctk.CTkFrame(self)
        frame_top.pack(anchor='nw', padx=10, pady=10)

        ctk.CTkLabel(frame_top, text="Date :").pack(side="left")
        self.date_var = ctk.StringVar(value=datetime.today().strftime("%Y-%m-%d"))
        
        # Le label d'affichage de la date devient cliquable pour ouvrir le calendrier
        self.date_display_label = ctk.CTkLabel(frame_top, textvariable=self.date_var, width=120, 
                                               fg_color="transparent", cursor="hand2") # Change cursor to indicate clickability
        self.date_display_label.pack(side="left", padx=5)
        self.date_display_label.bind("<Button-1>", self.open_calendar_from_label) # Bind left-click to open calendar

        # --- Recherche ---
        frame_search = ctk.CTkFrame(self)
        frame_search.pack(fill="x", padx=10)

        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(frame_search, textvariable=self.search_var, placeholder_text="Rechercher un professeur...")
        self.search_entry.pack(fill="x", padx=5, pady=5)
        self.search_entry.bind("<Return>", self.on_enter_pressed)

        # --- Treeview ---
        frame_tree = ctk.CTkFrame(self)
        frame_tree.pack(fill="both", expand=True, padx=10, pady=10)

        colonnes = ("Nom et Prénoms", "Nombre d'heures")
        self.tree = ttk.Treeview(frame_tree, columns=colonnes, show="headings")
        for col in colonnes:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=200 if col == "Nom et Prénoms" else 75, anchor="w")

        self.tree.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(frame_tree, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")

        self.tree.bind("<Double-1>", self.on_double_click)

        # --- Boutons ---
        btn_frame = ctk.CTkFrame(self)
        btn_frame.pack(pady=5)

        btn_enregistrer = ctk.CTkButton(btn_frame, text="Enregistrer", fg_color="#2ecc71", 
        hover_color="#27ae60",command=self.enregistrer)
        btn_enregistrer.pack(side="left", padx=5)

        btn_exporter_excel = ctk.CTkButton(btn_frame, text="Exporter vers Excel", command=self.exporter_excel)
        btn_exporter_excel.pack(side="left", padx=5)

        # Initialisation
        self.update_treeview()

    def open_calendar_from_label(self, event=None): # Added event parameter as it's a bind callback
        if self.calendar_toplevel is not None and self.calendar_toplevel.winfo_exists():
            return # Calendar is already open, do nothing

        self.calendar_toplevel = Toplevel(self)
        self.calendar_toplevel.transient(self.master) # Set the calendar window as transient for the main app window
        self.calendar_toplevel.grab_set() # Make the calendar window modal

        # Position the calendar window relative to the label
        # Get the position of the date_display_label
        x_label = self.date_display_label.winfo_rootx()
        y_label = self.date_display_label.winfo_rooty()
        height_label = self.date_display_label.winfo_height()

        # Position the calendar just below the label
        x_cal = x_label
        y_cal = y_label + height_label + 5 # Add a small offset

        self.calendar_toplevel.geometry(f"+{x_cal}+{y_cal}")

        # Get current date from date_var
        current_date_str = self.date_var.get()
        try:
            current_date = datetime.strptime(current_date_str, "%Y-%m-%d").date()
        except ValueError:
            current_date = datetime.today().date()

        cal = Calendar(self.calendar_toplevel, selectmode='day',
                       year=current_date.year,
                       month=current_date.month,
                       day=current_date.day,
                       date_pattern='y-mm-dd')
        cal.pack(pady=5, padx=5) # Reduced padding for a more compact dropdown feel

        def on_date_select():
            selected_date = cal.selection_get()
            self.date_var.set(selected_date.strftime("%Y-%m-%d"))
            self.calendar_toplevel.destroy()
            self.calendar_toplevel = None # Reset the reference
            self.update_treeview(self.search_var.get()) # Refresh treeview with new date

        # Bind date selection directly to a function (no separate button)
        # This makes the calendar close and update as soon as a date is clicked
        cal.bind("<<CalendarSelected>>", lambda event: on_date_select())

        # Close the calendar if focus is lost (simulating dropdown behavior)
        self.calendar_toplevel.bind("<FocusOut>", lambda e: self.calendar_toplevel.destroy() if self.calendar_toplevel is not None and self.calendar_toplevel.winfo_exists() and e.widget != self.calendar_toplevel else None)
        # We need to make sure the focusout is not triggered by clicking on the calendar itself
        self.calendar_toplevel.bind("<Map>", lambda e: self.calendar_toplevel.focus_set()) # Set focus to toplevel when it appears


    def get_personnels_non_salairebase(self, nom_recherche=""):
        if conn is None:
            return []
        try:
            if nom_recherche:
                cursor.execute("""
                    SELECT p.id, p.nom, p.prenom
                    FROM tb_personnel p
                    WHERE NOT EXISTS (SELECT 1 FROM tb_salairebasepers s WHERE s.idpers = p.id)
                    AND (p.nom ILIKE %s OR p.prenom ILIKE %s)
                    ORDER BY p.nom ASC, p.prenom ASC
                """, (f"%{nom_recherche}%", f"%{nom_recherche}%"))
            else:
                cursor.execute("""
                    SELECT p.id, p.nom, p.prenom
                    FROM tb_personnel p
                    WHERE NOT EXISTS (SELECT 1 FROM tb_salairebasepers s WHERE s.idpers = p.id)
                    ORDER BY p.nom ASC, p.prenom ASC
                """)
            return cursor.fetchall()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("Erreur SQL", f"Erreur lors du chargement des professeurs non salairebase.\n{e}")
            return []

    

    def get_presence_for_date(self, date_recherche):
        if conn is None:
            return {}
        try:
            cursor.execute("""
                SELECT p.nom || ' ' || p.prenom, pr.nbheure
                FROM tb_presencepers pr
                JOIN tb_personnel p ON pr.idpers = p.id
                WHERE pr.date = %s
            """, (date_recherche,))
            return {row[0]: row[1] for row in cursor.fetchall()}
        except Exception as e:
            conn.rollback()
            messagebox.showerror("Erreur SQL", f"Erreur lors du chargement des présences pour la date '{date_recherche}'.\n{e}")
            return {}

    def update_treeview(self, nom_recherche=""):
        for row in self.tree.get_children():
            self.tree.delete(row)

        liste_personnels_data = self.get_personnels_non_salairebase(nom_recherche)
        self.liste_personnels = {f"{nom} {prenom}": id_pers for id_pers, nom, prenom in liste_personnels_data}

        # Get presence data for the selected date
        selected_date = self.date_var.get()
        self.presence_data_in_tree = self.get_presence_for_date(selected_date)

        for id_pers, nom, prenom in liste_personnels_data:
            full_name = f"{nom} {prenom}"
            nb_heure = self.presence_data_in_tree.get(full_name, "") # Get existing hours or empty string
            self.tree.insert("", "end", values=(full_name, nb_heure))

    def on_enter_pressed(self, event):
        recherche = self.search_var.get()
        self.update_treeview(recherche)

    def enregistrer(self):
        if conn is None:
            messagebox.showerror("Erreur", "Connexion à la base de données non établie.")
            return

        date_enregistrement = self.date_var.get()

        if not date_enregistrement:
            messagebox.showerror("Erreur", "Le champ date doit être rempli.")
            return

        try:
            for item in self.tree.get_children():
                nom_prenom = self.tree.item(item)['values'][0]
                nbheure = self.tree.item(item)['values'][1]

                idpers = self.liste_personnels.get(nom_prenom)
                if not idpers:
                    messagebox.showwarning("Attention", f"Personnel non trouvé dans la liste pour enregistrement : {nom_prenom}")
                    continue

                if nbheure is not None and str(nbheure).strip() != "":
                    try:
                        nbheure_float = float(nbheure)
                        # Check if a record for this professor and date already exists
                        cursor.execute("""
                            SELECT id FROM tb_presencepers
                            WHERE idpers = %s AND date = %s
                        """, (idpers, date_enregistrement))
                        existing_record = cursor.fetchone()

                        if existing_record:
                            # Update existing record
                            cursor.execute("""
                                UPDATE tb_presencepers
                                SET nbheure = %s
                                WHERE id = %s
                            """, (nbheure_float, existing_record[0]))
                        else:
                            # Insert new record
                            cursor.execute("""
                                INSERT INTO tb_presencepers
                                (idpers, nbheure, date)
                                VALUES (%s, %s, %s)
                            """, (idpers, nbheure_float, date_enregistrement))
                    except ValueError:
                        messagebox.showwarning("Attention", f"Heure invalide pour {nom_prenom} : '{nbheure}'. Veuillez entrer un nombre valide.")
                    except Exception as e:
                        messagebox.showerror("Erreur SQL", f"Erreur lors de l'insertion/mise à jour pour {nom_prenom} : {e}")
                else:
                    # If nbheure is empty or None, delete any existing record for this date and prof
                    cursor.execute("""
                        DELETE FROM tb_presencepers
                        WHERE idpers = %s AND date = %s
                    """, (idpers, date_enregistrement))
                    
            conn.commit()
            messagebox.showinfo("Succès", "Données de présence enregistrées ou mises à jour.")
            self.update_treeview(self.search_var.get()) # Refresh treeview to show updated data
        except Exception as e:
            conn.rollback()
            messagebox.showerror("Erreur", f"Une erreur inattendue est survenue lors de l'enregistrement : {e}")

    def on_double_click(self, event):
        item = self.tree.identify('item', event.x, event.y)
        column_id = self.tree.identify_column(event.x)
        
        # Check if the double-clicked column is "Nombre d'heures" (which is column #2)
        if column_id == '#2':
            self.edit_treeview_cell(item, column_id)

    def edit_treeview_cell(self, item, column_id):
        # Get the bounding box of the cell
        x, y, width, height = self.tree.bbox(item, column_id)
        
        # Get the current value of the cell
        current_value = self.tree.item(item, 'values')[1] # 'values' is a tuple, index 1 is 'Nombre d\'heures'

        # Create a CTkEntry widget at the cell's position
        entry = ctk.CTkEntry(self.tree, width=width, height=height) 
        entry.place(x=x, y=y) # Now place only handles position, not size
        entry.insert(0, current_value)
        entry.focus_force() # Ensure the entry gets focus immediately

        def on_focus_out(event):
            new_value = entry.get()
            try:
                # Validate if the new value is a number if not empty
                if new_value.strip() != "":
                    float(new_value)
                
                # Update the Treeview with the new value
                values = list(self.tree.item(item, 'values'))
                values[1] = new_value # Update the 'Nombre d'heures' value
                self.tree.item(item, values=values)

            except ValueError:
                messagebox.showerror("Erreur de saisie", "Veuillez entrer un nombre valide pour les heures.")
                # Revert to the original value if invalid
                values = list(self.tree.item(item, 'values'))
                values[1] = current_value
                self.tree.item(item, values=values)
            finally:
                entry.destroy() # Destroy the entry widget

        # Bind Enter key to commit changes and destroy entry
        entry.bind('<Return>', on_focus_out)
        # Bind FocusOut event to commit changes and destroy entry
        entry.bind('<FocusOut>', on_focus_out)

    def exporter_excel(self):
        date_export = self.date_var.get()
        if conn is None:
            messagebox.showerror("Erreur", "Connexion à la base de données non établie. Impossible d'exporter.")
            return

        # Retrieve presence data specifically for the export date
        presence_data = self.get_presence_for_date(date_export)
        
        if presence_data:
            # Convert dictionary to list of lists for DataFrame
            data_for_df = [[name, hours] for name, hours in presence_data.items()]
            df = pd.DataFrame(data_for_df, columns=["Nom et Prénom", "Nombre d'heures"])
            try:
                nom_fichier = f"presence_personnel_{date_export}.xlsx"
                chemin_complet = os.path.join(chemin_bureau, nom_fichier)
                df.to_excel(chemin_complet, index=False)
                messagebox.showinfo("Exportation", f"Données exportées avec succès vers {chemin_complet}")
            except Exception as e:
                messagebox.showerror("Erreur", f"Erreur lors de l'exportation vers Excel : {e}")
        else:
            messagebox.showinfo("Info", "Aucune donnée de présence à exporter pour cette date.")

# Exemple d'utilisation
if __name__ == "__main__":
    ctk.set_appearance_mode("light")   # ou "dark"
    ctk.set_default_color_theme("blue") # ou un autre thème

    app = ctk.CTk()
    app.title("Gestion de la présence des professeurs")
    app.geometry("700x700")
    
    # Check if DB connection was successful before creating the page
    if conn is not None:
        page = PagePresence(app)
        app.mainloop()
    else:
        app.destroy() # Close the app if no DB connection