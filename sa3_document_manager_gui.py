import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from threading import Thread

import webbrowser

# Make sure the SA3DocumentManager class is accessible
from sa3_document_manager import SA3DocumentManager, get_sorted_df

def open_url(url):
    webbrowser.open(url)

class SA3GuiApp:
    def __init__(self, root):
        self.root = root
        self.root.title("3GPP SA3 Document Manager GUI")

        # Initialize manager
        self.manager = SA3DocumentManager()

        # Top Frame: Meeting Selection
        meeting_frame = ttk.Frame(root, padding=10)
        meeting_frame.pack(fill=tk.X)

        ttk.Label(meeting_frame, text="Select Meeting:").pack(side=tk.LEFT)
        self.meeting_var = tk.StringVar()
        self.meeting_dropdown = ttk.Combobox(meeting_frame, textvariable=self.meeting_var, width=40)
        self.meeting_dropdown.pack(side=tk.LEFT, padx=5)
        self.meeting_dropdown.bind("<<ComboboxSelected>>", self.on_meeting_selected)

        # Status Frame (below meeting selection)
        status_frame = ttk.Frame(root, padding=10, relief=tk.GROOVE)
        status_frame.pack(fill=tk.X)
        ttk.Label(status_frame, text="Status:").pack(anchor=tk.W)
        self.status_text = tk.Label(status_frame, text="", justify=tk.LEFT, anchor=tk.W)
        self.status_text.pack(fill=tk.X)

        # Middle Frame: Filter
        filter_frame = ttk.Frame(root, padding=10)
        filter_frame.pack(fill=tk.BOTH, expand=True)

        # Filter Options - larger box, pairs agenda item & description
        ttk.Label(filter_frame, text="Filter Options:").pack(anchor=tk.W)
        self.filter_options_text = scrolledtext.ScrolledText(filter_frame, state='disabled')
        self.filter_options_text.pack(fill=tk.BOTH, pady=5, expand=True)

        ttk.Label(filter_frame, text="Enter Filter:").pack(anchor=tk.W)
        self.filter_entry = tk.Text(filter_frame, height=4)
        self.filter_entry.pack(fill=tk.X)

        self.apply_filter_button = ttk.Button(filter_frame, text="Apply Filter", command=self.apply_filter)
        self.apply_filter_button.pack(padx=5, pady=5, side=tk.LEFT, anchor='e', expand=True)

        self.apply_filter_button = ttk.Button(filter_frame, text="?", command=self.show_filter_info)
        self.apply_filter_button.pack(pady=5, side=tk.RIGHT, anchor='w', expand=True)

        # Bottom Frame: Documents Overview + Download
        documents_frame = ttk.Frame(root, padding=10)
        documents_frame.pack(fill=tk.BOTH, expand=True)

        self.filtered_documents_num = tk.Label(documents_frame, text="Filtered Documents: 0")
        self.filtered_documents_num.pack(anchor=tk.W)
        self.docs_overview = scrolledtext.ScrolledText(documents_frame, height=15)
        self.docs_overview.pack(fill=tk.BOTH, expand=True, pady=5)

        self.download_button = ttk.Button(documents_frame, text="Download Filtered Documents", command=self.download_documents)
        self.download_button.pack(padx=5, pady=5, side=tk.LEFT, anchor='e', expand=True)

        self.create_table_button = ttk.Button(documents_frame, text="Create Table", command=self.create_table_from_filtered)
        self.create_table_button.pack(padx=5, pady=5, side=tk.RIGHT, anchor='w', expand=True)

        # Bottom right Quit button
        quit_frame = ttk.Frame(root, padding=10)
        quit_frame.pack(fill=tk.BOTH, side=tk.BOTTOM, anchor=tk.SE)
        exit_btn = ttk.Button(quit_frame, text="Quit", command=root.quit)
        exit_btn.pack(anchor=tk.SE)
        
        # Load meetings initially
        self.load_meetings()
        
        self.update_status()

    def fetch_meetings(self):
        meetings = self.manager.get_available_meetings(limit=50)
        self.meeting_dropdown['values'] = meetings

    def fetch_meeting_info(self):
        try:
            self.filter_options_text.config(state='normal')
            self.filter_options_text.delete('1.0', tk.END)
            options = self.manager.get_filter_options()
            self.manager.documents_df
            agenda_items = options.get("agenda", [])
            agenda_descs = []
            for ai in agenda_items:
                rows = self.manager.documents_df.loc[self.manager.documents_df['Agenda item'] == ai]
                agenda_descs.append(rows.iloc[0]["Agenda item description"])
            self.filter_options_text.insert(tk.END, "agenda:\tagenda_desc:\n")
            for item, desc in zip(agenda_items, agenda_descs):
                self.filter_options_text.insert(tk.END, f"{item} \t {desc}\n")
            for key, vals in options.items():
                # skip agernda items and descriptions, this is already done above
                if "agenda" in key:
                    continue
                self.filter_options_text.insert(tk.END, f"\n{key}:\n")
                # split the sources
                if "source" in key:
                    vals = [v.split(",") for v in vals]
                    vals = [source for sources in vals for source in sources]
                if vals:
                    vals = sorted(list(set(vals)))
                    if isinstance(vals, list):
                        sample_vals = vals[:50]
                        self.filter_options_text.insert(tk.END, "  " + ", ".join(str(v) for v in sample_vals) + ("\n" if len(vals) <= 50 else " ...\n"))
                    else:
                        self.filter_options_text.insert(tk.END, f"  {vals}\n")
                else:
                    self.filter_options_text.insert(tk.END, "  (none)\n")
            self.filter_options_text.config(state='disabled')
            self.update_status()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load meetings: {str(e)}")
            self.filter_options_text.config(state='normal')
            self.filter_options_text.delete('1.0', tk.END)
            self.filter_options_text.config(state='disabled')
        
    def load_meetings(self):
        """Load available meetings from FTP"""
        # self.meeting_dropdown['values'] = []
        # self.meeting_var.set('')
        self.docs_overview.delete('1.0', tk.END)
        self.filter_options_text.config(state='normal')
        self.filter_options_text.delete('1.0', tk.END)
        self.filter_options_text.config(state='disabled')
        
        Thread(target=self.fetch_meetings).start()

    def on_meeting_selected(self, event=None):
        meeting = self.meeting_var.get()
        if not meeting:
            return
        self.docs_overview.delete('1.0', tk.END)
        self.manager.select_meeting(meeting)  # auto-download index
        self.fetch_meeting_info()
        self.update_status()

    def apply_filter(self):
        filter_text = self.filter_entry.get('1.0', tk.END).strip()
        if not filter_text:
            messagebox.showinfo("Info", "Please enter a filter query.")
            return
        try:
            # Apply filter - using your existing apply filter method
            # This should handle boolean expressions as implemented
            filtered_df = self.manager.apply_boolean_filters(filter_text)
            filtered_df = get_sorted_df(filtered_df)
            self.manager.filtered_documents = filtered_df
            self.manager.filter_params = filter_text
            self.docs_overview.delete('1.0', tk.END)
            if filtered_df.empty:
                self.docs_overview.insert(tk.END, "No documents match the filter.\n")
                return
            index = 0
            for idx, row in filtered_df.head(50).iterrows():  # Show first 50 entries
                brief = f"{row.get('TDoc','')} | {row.get('Agenda item','')} | {row.get('Title','')} | {row.get('Source','')}\n"
                self.docs_overview.insert(tk.END, brief)
                
                # add hyperlink
                index = index + 1 # current line, idx is a hashable
                tag = f"hyperlink{index}"
                self.docs_overview.tag_configure(tag, foreground="blue", underline=True)
                url = f"{self.manager.meeting_https_path}/{row.get('TDoc','')}.zip"
                self.docs_overview.tag_bind(tag, "<Button-1>", lambda _, url=url: open_url(url))
                hyperlink_start = f"{index}.0"
                hyperlink_end = f"{index}.0 + 9c"
                self.docs_overview.tag_add(tag, hyperlink_start, hyperlink_end)
            if len(filtered_df) > 50:
                self.docs_overview.insert(tk.END, f"\n...and {len(filtered_df) - 50} more documents.\n")
        except Exception as e:
            messagebox.showerror("Filter Error", str(e))

        self.update_status()

    def download_documents(self):
        if self.manager.filtered_documents is None or self.manager.filtered_documents.empty:
            messagebox.showinfo("Info", "No filtered documents to download. Please apply filters first.")
            return
        def do_download():
            try:
                self.manager.download_documents(self.manager.filtered_documents)
                messagebox.showinfo("Success", "Filtered documents downloaded successfully.")
            except Exception as e:
                messagebox.showerror("Download Error", str(e))
        Thread(target=do_download).start()

    def create_table_from_filtered(self):
        if self.manager.filtered_documents is None or self.manager.filtered_documents.empty:
            messagebox.showinfo("Info", "No filtered documents available. Please apply a filter first.")
            return
        try:
            # Use existing manager method to create a markdown table (all filtered documents)
            markdown_table = self.manager.create_contribution_table(self.manager.filtered_documents, table_title="Filtered Contributions")
            
            # Optionally save the markdown content to a temp file
            filename = self.manager.save_markdown_table(markdown_table)
            
            # Inform user of success and show preview
            messagebox.showinfo("Success", f"Table created and saved as:\n{filename}")
            
            # Show preview (first few lines) in the documents overview box
            self.docs_overview.delete('1.0', tk.END)
            preview_lines = '\n'.join(markdown_table.splitlines()[:20])
            self.docs_overview.insert(tk.END, preview_lines + '\n...\n(Table preview truncated)')
            
            # Update status bar
            self.update_status()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to create table: {str(e)}")

    def show_filter_info(self):
        filter_info = """
🔍 ENHANCED BOOLEAN FILTERING:
• Simple: title=SCAS,Nokia agenda_desc="Security Assurance" (OR logic)
• Boolean AND: title=SCAS & source=Nokia  
• Boolean OR: title=SCAS | agenda_desc="Security Assurance"
• Negation: title=SCAS & source=~Femto
• Complex: title="Machine Learning" | agenda_desc="Network Slicing" & source=Nokia
• agenda=1,2,3               - Filter by agenda items
• agenda_desc=keyword1,keyword2 - Filter by agenda item description keywords
• source=Huawei,Nokia        - Filter by contributing companies
• title=security,auth        - Filter by keywords in document title
• title="post quantum"      - Use quotes for multi-word keywords
• wi=PQC_5G,Net_Slicing      - Filter by work items
• spec=33.501,24.501         - Filter by specifications
• type=CR,LS,discussion      - Filter by document type
• release=Rel-18,Rel-19      - Filter by 3GPP release

🔣 BOOLEAN OPERATORS:
• & (AND): title=SCAS & source=Nokia
• | (OR): title=SCAS | agenda_desc="Security Assurance"  
• ~ (NOT): source=~Femto
        """
        
        win = tk.Toplevel(padx=5, pady=5)
        win.wm_title("Filter Semantics")

        l = tk.Label(win, text=filter_info, justify=tk.LEFT)
        l.grid(row=0, column=0)

        b = ttk.Button(win, text="Okay", command=win.destroy, padding=5)
        b.grid(row=1, column=0)        

    def update_status(self):
        try:
            info = [
                f"Meeting: {self.manager.current_meeting or 'Not selected'}",
                f"Indexed Documents: {len(self.manager.documents_df) if self.manager.documents_df is not None else 0}",
            ]
            self.status_text.config(text="   ".join(info))
        except Exception:
            self.status_text.config(text="Cannot retrieve status.")
            
        self.filtered_documents_num.config(text=f"Filtered Documents: {len(self.manager.filtered_documents) if hasattr(self.manager, 'filtered_documents') and self.manager.filtered_documents is not None else 0}")

if __name__ == "__main__":
    root = tk.Tk()
    app = SA3GuiApp(root)
    root.mainloop()
