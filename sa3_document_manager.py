#!/usr/bin/env python3
"""
3GPP SA3 Meeting Document Management Tool - FTP Version (Production)

This application uses ftplib to connect directly to 3GPP FTP servers for authentic data access.
NO SAMPLE DATA - Real FTP data only or error messages.

Features:
- Direct FTP connection to www.3gpp.org
- Automatic index file download after meeting selection
- Flexible Excel index file detection (any .xlsx in meeting folder)
- User-specified index file path as fallback
- Multi-criteria document filtering including title and agenda description keywords
- Support for quoted keywords with spaces
- Company contribution markdown tables with BSI as default
- Enhanced table generation for own vs. others contributions
- Automatic document downloads via FTP

Author: SA3 Delegate Helper
Version: 3.5 - Final Production with Enhanced Keyword Filtering
"""

import pandas as pd
import ftplib
import os
from pathlib import Path
import re
import sys
from typing import List, Dict, Any, Optional
import time
import argparse
from datetime import datetime, timezone
import shlex

class SA3DocumentManager:
    """
    3GPP SA3 Meeting Document Management System - Final Production FTP Version

    This tool uses ftplib to connect directly to 3GPP FTP servers.
    NO SAMPLE DATA - Real FTP data only.
    Automatic index download after meeting selection.
    BSI as default company with enhanced keyword filtering.
    """

    def __init__(self):
        self.ftp_server = "ftp.3gpp.org"
        self.base_ftp_path = "/tsg_sa/WG3_Security"
        self.sync_ftp_path = "/Meetings_3GPP_SYNC/SA3"
        self.my_company = "BSI"  # Default company
        self.current_meeting = None
        self.documents_df = None
        self.meeting_ftp_path = None
        self.meeting_https_path = None
        self.filtered_documents = None
        self.cached_meetings = None
        self.filter_params = None
        self.last_error = None

    def connect_ftp(self, timeout: int = 30) -> ftplib.FTP:
        """
        Establish connection to 3GPP FTP server

        Args:
            timeout: Connection timeout in seconds

        Returns:
            FTP connection object

        Raises:
            Exception: If FTP connection fails
        """
        last_exc = None
        for attempt in range(1, 4):
            ftp = ftplib.FTP()
            try:
                ftp.connect(self.ftp_server, timeout=timeout)
                ftp.login()  # Anonymous login
                print(f"✅ Connected to FTP server: {self.ftp_server}")
                return ftp
            except Exception as e:
                last_exc = e
                try:
                    ftp.close()
                except Exception:
                    pass
                print(f"❌ FTP connection attempt {attempt}/3 failed: {str(e)}")
                if attempt < 3:
                    time.sleep(2)
        raise last_exc

    def parse_ftp_directory_for_meetings(self, directory_listing: List[str]) -> List[str]:
        """
        Parse FTP directory listing and extract SA3 meeting folders

        Args:
            directory_listing: List of directory entries from FTP.nlst()

        Returns:
            List of meeting folder names sorted from latest to oldest
        """
        meetings = []

        for entry in directory_listing:
            # Extract just the folder name (remove path if present)
            folder_name = entry.split('/')[-1]

            # Look for TSGS3 folders
            if folder_name.startswith('TSGS3_'):
                # Extract the meeting number for sorting
                number_match = re.search(r'TSGS3_(\d+)', folder_name)
                if number_match:
                    meeting_number = int(number_match.group(1))
                    meetings.append((meeting_number, folder_name))

        # Sort by meeting number (descending - latest first)
        meetings.sort(key=lambda x: x[0], reverse=True)

        # Return just the folder names
        return [meeting[1] for meeting in meetings]

    def get_available_meetings(self, use_cache: bool = True, limit: int = 20) -> List[str]:
        """
        Get list of available SA3 meetings from FTP server

        Args:
            use_cache: Use cached results if available
            limit: Maximum number of meetings to return (0 for all)

        Returns:
            List of meeting names sorted from latest to oldest

        Raises:
            Exception: If FTP connection fails and no cached data available
        """
        if use_cache and self.cached_meetings is not None:
            return self.cached_meetings[:limit] if limit > 0 else self.cached_meetings

        try:
            print("🔄 Connecting to 3GPP FTP server to list meetings...")

            with self.connect_ftp() as ftp:
                # Change to the SA3 directory
                ftp.cwd(self.base_ftp_path)

                # Get directory listing - just folder names
                folder_names = ftp.nlst()

                meetings = self.parse_ftp_directory_for_meetings(folder_names)

                if meetings:
                    self.cached_meetings = meetings
                    print(f"✅ Found {len(meetings)} meetings from FTP server")
                    return meetings[:limit] if limit > 0 else meetings
                else:
                    raise Exception("No TSGS3 meetings found in FTP directory")

        except ftplib.all_errors as e:
            error_msg = f"FTP error: {str(e)}"
            if self.cached_meetings is not None:
                print(f"⚠️  {error_msg}")
                print("📋 Using cached meeting list...")
                return self.cached_meetings[:limit] if limit > 0 else self.cached_meetings
            else:
                print(f"❌ {error_msg}")
                raise Exception(f"Cannot access FTP server and no cached meetings available: {error_msg}")

        except Exception as e:
            error_msg = f"Error accessing FTP server: {str(e)}"
            if self.cached_meetings is not None:
                print(f"⚠️  {error_msg}")
                print("📋 Using cached meeting list...")
                return self.cached_meetings[:limit] if limit > 0 else self.cached_meetings
            else:
                print(f"❌ {error_msg}")
                raise Exception(f"Cannot access FTP server and no cached meetings available: {error_msg}")

    def select_meeting(self, meeting_identifier: str) -> bool:
        """
        Select a specific SA3 meeting and automatically download index

        Args:
            meeting_identifier: Meeting identifier (e.g., "124" or "TSGS3_124_Wuhan")

        Returns:
            True if meeting selected and index downloaded successfully
        """
        try:
            # Get available meetings to validate
            available_meetings = self.get_available_meetings(limit=0)
        except Exception as e:
            print(f"❌ Cannot validate meeting - FTP server unavailable: {str(e)}")
            # Still allow selection for offline scenarios

        if not meeting_identifier.startswith("TSGS3_"):
            # If just number provided, try to find matching meeting
            if hasattr(self, 'cached_meetings') and self.cached_meetings:
                matches = [m for m in self.cached_meetings if f"TSGS3_{meeting_identifier}" in m]
                if matches:
                    meeting_identifier = matches[0]
                else:
                    meeting_identifier = f"TSGS3_{meeting_identifier}"
                    print(f"⚠️  Meeting {meeting_identifier} not found in available meetings")
            else:
                meeting_identifier = f"TSGS3_{meeting_identifier}"

        old_meeting = self.current_meeting
        self.current_meeting = meeting_identifier
        self.meeting_ftp_path = f"{self.base_ftp_path}/{meeting_identifier}/Docs"
        self.meeting_https_path = f"https://{self.ftp_server}{self.base_ftp_path}/{meeting_identifier}/Docs"
        self.last_error = None
        if old_meeting != meeting_identifier:
            # Do not leave another meeting's documents loaded for this meeting.
            self.documents_df = None
            self.filtered_documents = None

        print(f"✅ Selected meeting: {self.current_meeting}")
        print(f"   FTP path: {self.ftp_server}{self.meeting_ftp_path}")

        # Automatically download index file
        print("\n🔄 Automatically downloading index file...")
        try:
            self.download_meeting_index()
            if self.documents_df is None:
                raise Exception("Index file loaded but no document data is available")
            print("✅ Index file downloaded automatically after meeting selection")
            return True
        except Exception as e:
            self.last_error = str(e)
            print(f"⚠️  Could not automatically download index: {str(e)}")
            print("💡 You can manually download with 'get_index' or 'get_index <filename>'")
            return False

    def find_index_file(self, ftp: ftplib.FTP) -> Optional[str]:
        """
        Find the Excel index file in the meeting directory

        Args:
            ftp: Active FTP connection positioned at meeting Docs directory

        Returns:
            Filename of the Excel index file or None if not found
        """
        try:
            files = ftp.nlst()
            print(f"📋 Found {len(files)} files in meeting directory")

            # Look for Excel files
            xlsx_files = [f for f in files if f.endswith('.xlsx')]

            if len(xlsx_files) == 0:
                print("   No Excel (.xlsx) files found")
                return None
            elif len(xlsx_files) == 1:
                print(f"   Found Excel file: {xlsx_files[0]}")
                return xlsx_files[0]
            else:
                print(f"   Multiple Excel files found: {xlsx_files}")
                # Try to identify the most likely index file
                likely_names = ['TDoc_List', 'DocList', 'Index', 'Meeting']
                for likely in likely_names:
                    matches = [f for f in xlsx_files if likely in f]
                    if len(matches) == 1:
                        print(f"   Selected likely index file: {matches[0]}")
                        return matches[0]

                # If no clear match, return the first one and warn user
                print(f"   ⚠️  Cannot determine which Excel file is the index. Using: {xlsx_files[0]}")
                print(f"   💡 If this is wrong, use 'get_index <filename>' to specify manually")
                return xlsx_files[0]

        except Exception as e:
            print(f"❌ Error listing directory: {str(e)}")
            return None

    def _get_remote_mtime(self, ftp: ftplib.FTP, filename: str) -> Optional[float]:
        """
        Get the modification time of a remote file via FTP MDTM

        Args:
            ftp: Active FTP connection positioned in the file's directory
            filename: Remote filename

        Returns:
            Modification time as a UTC POSIX timestamp, or None if unavailable
        """
        try:
            response = ftp.sendcmd(f'MDTM {filename}')
            # Typical response: '213 20250928092400'
            timestamp = response.split()[-1]
            remote_dt = datetime.strptime(timestamp, '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
            return remote_dt.timestamp()
        except Exception as e:
            print(f"⚠️  Could not determine remote modification time for {filename}: {str(e)}")
            return None

    def _load_index_file(self, local_filename: str) -> None:
        """
        Load an index file from disk into the documents DataFrame

        Args:
            local_filename: Local path of the Excel index file

        Raises:
            Exception: If the file cannot be read or parsed
        """
        self.documents_df = pd.read_excel(local_filename)

        p = re.compile(r"((TR)?|(TS)?)( )?\d{2}\.\d{3}")

        for index, row in self.documents_df.iterrows():
            if isinstance(row['Spec'], float):  # falls back to float NaN if empty
                result = p.search(row['Title'])
                if result is None:
                    continue
                try:
                    row['Spec'] = result.group(0)
                except Exception as e:
                    print(e)

        print(f"   Found {len(self.documents_df)} documents")
        print(f"   Columns: {list(self.documents_df.columns)}")

        # Show a preview of the data structure
        if len(self.documents_df) > 0:
            print("\n📋 Document structure preview:")
            preview_cols = ['TDoc', 'Title', 'Source'] if all(col in self.documents_df.columns for col in ['TDoc', 'Title', 'Source']) else self.documents_df.columns[:3]
            print(self.documents_df[preview_cols].head(3).to_string(index=False))

    def _use_cached_index(self, ftp: ftplib.FTP, remote_filename: str, local_filename: str) -> bool:
        """
        Check whether the locally cached index can be used instead of downloading

        Uses the online file's MDTM timestamp: the cache is reused when it is at
        least as new as the online file. If the cache is missing, stale or cannot
        be read, False is returned so the caller downloads a fresh copy.

        Args:
            ftp: Active FTP connection positioned in the meeting Docs directory
            remote_filename: Name of the index file on the FTP server
            local_filename: Local cached index path

        Returns:
            True if the cached index was loaded successfully
        """
        if not os.path.exists(local_filename):
            print(f"📦 No local cache found ({local_filename}); will download from server")
            return False

        remote_mtime = self._get_remote_mtime(ftp, remote_filename)
        local_mtime = os.path.getmtime(local_filename)

        if remote_mtime is not None and remote_mtime <= local_mtime:
            print(f"📦 Local index cache is up to date: {local_filename}")
            try:
                self._load_index_file(local_filename)
                return True
            except Exception as e:
                print(f"⚠️  Could not read cached index ({str(e)}); downloading a fresh copy")
                return False

        if remote_mtime is not None:
            print(f"🔄 Online index is newer than local cache; downloading update")
        else:
            print("⚠️  Cannot compare versions; downloading to be safe")

        return False

    def download_meeting_index(self, custom_filename: Optional[str] = None) -> bool:
        """
        Load the Excel index file for the current meeting, using a local cache when possible

        Checks for a locally cached index, compares its modification time with the
        online file, and only downloads when the online version is newer (or when
        no usable cache exists).

        Args:
            custom_filename: Optional custom filename/path for the index file

        Returns:
            True if the index is loaded successfully

        Raises:
            Exception: If meeting not selected or no index is available
        """
        if not self.current_meeting:
            raise Exception("No meeting selected. Please select a meeting first.")

        local_filename = f"meeting_index_{self.current_meeting}.xlsx"

        try:
            print(f"🔄 Connecting to FTP server to check meeting index...")

            with self.connect_ftp() as ftp:
                # Try to change to the meeting Docs directory
                try:
                    ftp.cwd(self.meeting_ftp_path)
                    print(f"📁 Accessing: {self.meeting_ftp_path}")
                except ftplib.error_perm as e:
                    raise Exception(f"Directory not accessible: {self.meeting_ftp_path} - {str(e)}")

                # Determine which file to download
                if custom_filename:
                    # User specified a custom filename
                    filename_to_download = custom_filename
                    print(f"🎯 Using user-specified file: {filename_to_download}")

                    # Check if file exists
                    try:
                        files = ftp.nlst()
                        if filename_to_download not in files:
                            raise Exception(f"Specified file '{filename_to_download}' not found in directory")
                    except Exception as e:
                        print(f"⚠️  Could not verify file existence: {str(e)}")
                        print("   Attempting download anyway...")
                else:
                    # Auto-detect Excel file
                    filename_to_download = self.find_index_file(ftp)
                    if not filename_to_download:
                        raise Exception("No Excel (.xlsx) index file found in meeting directory")

                # Reuse the cached copy when it is as new as the online version
                if self._use_cached_index(ftp, filename_to_download, local_filename):
                    return True

                print(f"🔄 Downloading: {filename_to_download}")

                # Download to a temporary file first so a failed transfer cannot
                # corrupt a previously cached index
                tmp_filename = f"{local_filename}.part"

                try:
                    with open(tmp_filename, 'wb') as local_file:
                        ftp.retrbinary(f'RETR {filename_to_download}', local_file.write)

                    os.replace(tmp_filename, local_filename)
                    self._load_index_file(local_filename)

                    print(f"✅ Successfully downloaded and loaded {filename_to_download}")
                    return True

                except ftplib.error_perm as e:
                    raise Exception(f"Cannot download file '{filename_to_download}': {str(e)}")
                except Exception as e:
                    raise Exception(f"Error processing {filename_to_download}: {str(e)}")
                finally:
                    if os.path.exists(tmp_filename):
                        try:
                            os.remove(tmp_filename)
                        except OSError:
                            pass

        except ftplib.all_errors as e:
            # Fall back to the local cache when the server is unreachable
            if os.path.exists(local_filename):
                print(f"⚠️  FTP error: {str(e)}")
                print(f"📦 Using local index cache: {local_filename}")
                self._load_index_file(local_filename)
                return True
            raise Exception(f"FTP error: {str(e)}")
        except Exception as e:
            if "No Excel" in str(e) or "Directory not accessible" in str(e) or "Cannot download file" in str(e):
                raise e
            else:
                raise Exception(f"Error downloading meeting index: {str(e)}")

    def get_filter_options(self) -> Dict[str, List[str]]:
        """
        Get available filter options from the current document set

        Returns:
            Dictionary containing filter options

        Raises:
            Exception: If no document data is loaded
        """
        if self.documents_df is None:
            raise Exception("No document data loaded. Please select a meeting first (index will auto-download).")

        return {
            'agenda': sorted(self.documents_df['Agenda item'].dropna().unique().tolist()) if 'Agenda item' in self.documents_df.columns else [],
            'agenda_desc': sorted([desc for desc in self.documents_df['Agenda item description'].dropna().unique().tolist() if desc]) if 'Agenda item description' in self.documents_df.columns else [],
            'source': sorted(self.documents_df['Source'].dropna().unique().tolist()) if 'Source' in self.documents_df.columns else [],
            'type': sorted(self.documents_df['Type'].dropna().unique().tolist()) if 'Type' in self.documents_df.columns else [],
            'release': sorted([r for r in self.documents_df['Release'].dropna().unique().tolist() if r]) if 'Release' in self.documents_df.columns else [],
            'spec': sorted([s for s in self.documents_df['Spec'].dropna().unique().tolist() if s]) if 'Spec' in self.documents_df.columns else [],
            'status': sorted([st for st in self.documents_df['TDoc Status'].dropna().unique().tolist() if st]) if 'TDoc Status' in self.documents_df.columns else [],
            'wi': sorted([wi for wi in self.documents_df['Related WIs'].dropna().unique().tolist() if wi]) if 'Related WIs' in self.documents_df.columns else [],
            'title': ['Use: title=keyword1,keyword2 or title="multi word keyword"'],
        }

    def parse_filter_keywords(self, filter_value: str) -> List[str]:
        """
        Parse filter keywords, handling quoted strings with spaces

        Args:
            filter_value: The filter value string (e.g., 'security,auth,"post quantum"')

        Returns:
            List of parsed keywords
        """
        try:
            # Use shlex to properly parse quoted strings
            keywords = []
            # Split by comma first, then parse each part
            parts = filter_value.split(',')
            current_quoted = ""
            in_quote = False

            for part in parts:
                part = part.strip()
                if not in_quote and part.startswith('"') and part.endswith('"') and len(part) > 1:
                    # Complete quoted string in one part
                    keywords.append(part[1:-1])
                elif not in_quote and part.startswith('"'):
                    # Start of quoted string
                    in_quote = True
                    current_quoted = part[1:]
                elif in_quote and part.endswith('"'):
                    # End of quoted string
                    current_quoted += "," + part[:-1]
                    keywords.append(current_quoted)
                    current_quoted = ""
                    in_quote = False
                elif in_quote:
                    # Middle of quoted string
                    current_quoted += "," + part
                else:
                    # Regular unquoted keyword
                    keywords.append(part)

            # If we have an unclosed quote, add it as is
            if in_quote:
                keywords.append(current_quoted)

            return [kw.strip() for kw in keywords if kw.strip()]
        except Exception:
            # Fallback to simple comma split if parsing fails
            return [kw.strip() for kw in filter_value.split(',') if kw.strip()]

    def apply_filters(self, filters: Dict[str, Any]) -> pd.DataFrame:
        """
        Apply filters to the document DataFrame

        Args:
            filters: Dictionary containing filter criteria

        Returns:
            Filtered DataFrame

        Raises:
            Exception: If no document data is loaded
        """
        if self.documents_df is None:
            raise Exception("No document data loaded. Please select a meeting first (index will auto-download).")

        filtered_df = self.documents_df.copy()

        # Apply agenda item filter
        if filters.get('agenda') and 'Agenda item' in filtered_df.columns:
            filtered_df = filtered_df[filtered_df['Agenda item'] == filters['agenda']]

        # Apply agenda description keyword filter
        if filters.get('agenda_desc') and 'Agenda item description' in filtered_df.columns:
            keywords = filters['agenda_desc']
            if isinstance(keywords, str):
                keywords = self.parse_filter_keywords(keywords)
            elif isinstance(keywords, list) and len(keywords) == 1:
                keywords = self.parse_filter_keywords(keywords[0])

            if keywords:
                pattern = '|'.join(re.escape(kw) for kw in keywords)
                filtered_df = filtered_df[filtered_df['Agenda item description'].str.contains(pattern, case=False, na=False)]

        # Apply source filter
        if filters.get('source') and 'Source' in filtered_df.columns:
            source_pattern = '|'.join(re.escape(source) for source in filters['source'])
            filtered_df = filtered_df[filtered_df['Source'].str.contains(source_pattern, case=False, na=False)]

        # Apply keyword filter in title with quoted string support
        if filters.get('title') and 'Title' in filtered_df.columns:
            keywords = filters['title']
            if isinstance(keywords, str):
                keywords = self.parse_filter_keywords(keywords)
            elif isinstance(keywords, list) and len(keywords) == 1:
                keywords = self.parse_filter_keywords(keywords[0])

            if keywords:
                pattern = '|'.join(re.escape(kw) for kw in keywords)
                filtered_df = filtered_df[filtered_df['Title'].str.contains(pattern, case=False, na=False)]

        # Apply related WI filter
        if filters.get('wi') and 'Related WIs' in filtered_df.columns:
            wi_filter = filters['wi']
            if isinstance(wi_filter, str):
                wi_filter = [wi_filter]
            pattern = '|'.join(re.escape(wi) for wi in wi_filter)
            filtered_df = filtered_df[filtered_df['Related WIs'].str.contains(pattern, case=False, na=False)]

        # Apply spec filter
        if filters.get('spec') and 'Spec' in filtered_df.columns:
            filtered_df = filtered_df[filtered_df['Spec'].isin(filters['spec'])]

        # Apply type filter
        if filters.get('type') and 'Type' in filtered_df.columns:
            filtered_df = filtered_df[filtered_df['Type'].isin(filters['type'])]
        
        # Apply type filter
        if filters.get('status') and 'TDoc Status' in filtered_df.columns:
            filtered_df = filtered_df[filtered_df['TDoc Status'].isin(filters['status'])]
        
        # Apply release filter
        if filters.get('release') and 'Release' in filtered_df.columns:
            filtered_df = filtered_df[filtered_df['Release'].isin(filters['release'])]

        return filtered_df

    def create_contribution_table(self, docs_df: pd.DataFrame, company_name: str = None, 
                                exclude_own: bool = False, table_title: str = None) -> str:
        """
        Create a markdown table for document contributions (generalized function)

        Args:
            docs_df: DataFrame with document data
            company_name: Specific company to filter for (None for all)
            exclude_own: If True, exclude own company contributions
            table_title: Custom title for the table

        Returns:
            Markdown table as string

        Raises:
            Exception: If no document data is available
        """
        if docs_df is None or docs_df.empty:
            raise Exception("No document data available for table creation.")

        if 'Source' not in docs_df.columns:
            raise Exception("No Source column found in document data - cannot filter by company")

        # Apply company filtering
        if company_name:
            # Filter for specific company
            filtered_docs = docs_df[docs_df['Source'].str.contains(company_name, case=False, na=False)]
            table_type = f"{company_name} Contributions"
        elif exclude_own:
            # Exclude own company contributions  
            filtered_docs = docs_df[~docs_df['Source'].str.contains(self.my_company, case=False, na=False)]
            table_type = f"Other Contributions (excluding {self.my_company})"
        else:
            # All contributions
            filtered_docs = docs_df.copy()
            table_type = "All Contributions"

        if filtered_docs.empty:
            if company_name:
                raise Exception(f"No documents found for company '{company_name}' in current dataset")
            elif exclude_own:
                raise Exception(f"No documents found excluding {self.my_company} contributions")
            else:
                raise Exception("No documents found in current dataset")

        filtered_docs = get_sorted_df(filtered_docs)

        # Use custom title if provided
        final_title = table_title if table_title else table_type

        # Create markdown table with available columns
        markdown = f"# {final_title} - {self.current_meeting}\n\n"
        markdown += f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        markdown += f"Data source: 3GPP FTP Server ({self.ftp_server})\n"
        markdown += f"Filter: {self.filter_params}\n\n"
        markdown += f"Total contributions: {len(filtered_docs)}\n\n"

        # Define standard columns and check which are available
        standard_cols = ['TDoc', 'Agenda item', 'Spec', 'Title', 'Source', 'Type', 'Agenda item description', 'Release', 'Current Version', 'Related WIs', 'TDoc Status']
        available_cols = [col for col in standard_cols if col in filtered_docs.columns]

        # Create table header
        header_cols = available_cols + ['Comment', 'Status']
        markdown += "| " + " | ".join(header_cols) + " |\n"
        markdown += "|" + "------|" * len(header_cols) + "\n"

        # Create table rows
        for _, doc in filtered_docs.iterrows():
            row_values = []
            for idx, col in enumerate(available_cols):
                value = str(doc[col]) if pd.notna(doc[col]) else ''
                # Escape pipe characters
                value = value.replace('|', r'\|')
                if idx == 0: # TDoc column
                    value = f"[{value}]({self.meeting_https_path}/{value}.zip)"
                row_values.append(value)

            # Add empty comment and status columns
            row_values.extend(['', ''])

            markdown += "| " + " | ".join(row_values) + " |\n"

        return markdown

    def download_documents(self, filtered_docs: pd.DataFrame, download_path: str = "./downloads") -> bool:
        """
        Download the filtered documents from FTP server

        Args:
            filtered_docs: DataFrame containing documents to download
            download_path: Local path to store downloads

        Returns:
            True if download completed successfully

        Raises:
            Exception: If FTP connection fails or no meeting selected
        """
        if filtered_docs.empty:
            raise Exception("No documents to download - filtered result is empty")

        if not self.current_meeting:
            raise Exception("No meeting selected. Please select a meeting first.")

        # Check if TDoc column exists
        if 'TDoc' not in filtered_docs.columns:
            raise Exception("No TDoc column found in document data - cannot determine document names")

        Path(download_path).mkdir(exist_ok=True)

        print(f"\n📥 Downloading {len(filtered_docs)} documents via FTP...")

        try:
            with self.connect_ftp() as ftp:
                # Change to meeting docs directory
                ftp.cwd(self.meeting_ftp_path)

                # Get list of available files
                try:
                    available_files = ftp.nlst()
                    print(f"📋 {len(available_files)} files available on FTP server")
                except Exception as e:
                    raise Exception(f"Could not list FTP directory: {str(e)}")

                success_count = 0
                error_count = 0
                for _, doc in filtered_docs.iterrows():
                    try:
                        # Try different possible document formats
                        possible_filenames = [
                            f"{doc['TDoc']}.doc",
                            f"{doc['TDoc']}.docx", 
                            f"{doc['TDoc']}.pdf",
                            f"{doc['TDoc']}.zip"
                        ]

                        downloaded = False
                        for doc_filename in possible_filenames:
                            if doc_filename in available_files:
                                print(f"  📥 Downloading: {doc_filename}")

                                local_path = Path(download_path) / doc_filename

                                try:
                                    with open(local_path, 'wb') as local_file:
                                        ftp.retrbinary(f'RETR {doc_filename}', local_file.write)

                                    print(f"  ✅ {doc['TDoc']} - Downloaded successfully ({doc_filename})")
                                    downloaded = True
                                    break
                                except Exception as e:
                                    print(f"  ❌ Error downloading {doc_filename}: {str(e)}")

                        if downloaded:
                            success_count += 1
                        else:
                            print(f"  ❌ {doc['TDoc']} - Document not found on FTP server")
                            print(f"     Searched for: {', '.join(possible_filenames)}")
                            error_count += 1

                        time.sleep(0.1)  # Small delay between downloads

                    except Exception as e:
                        print(f"  ❌ Failed to process {doc['TDoc']}: {str(e)}")
                        error_count += 1

                print(f"\n📊 Download summary:")
                print(f"   ✅ Successfully downloaded: {success_count}")
                print(f"   ❌ Failed/Not found: {error_count}")
                print(f"   📁 Downloaded to: {download_path}")

                if success_count > 0:
                    return True
                else:
                    raise Exception("No documents could be downloaded from FTP server")

        except ftplib.all_errors as e:
            raise Exception(f"FTP error during download: {str(e)}")
        except Exception as e:
            if "No documents could be downloaded" in str(e):
                raise e
            else:
                raise Exception(f"Error during document download: {str(e)}")

    def save_markdown_table(self, markdown_content: str, filename: str = None) -> str:
        """Save markdown table to file"""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{self.current_meeting}_table_{timestamp}.md"

        with open(filename, 'w', encoding='utf-8') as f:
            f.write(markdown_content)

        return filename

    def parse_boolean_filter(self, filter_str: str) -> List:
        """Parse boolean filter string into components"""
        tokens = self.tokenize_filter(filter_str)
        
        conditions = []
        current_condition = []
        current_negated = False
        
        for token in tokens:
            if token == '~':
                current_negated = True
            elif token in ['&', '|']:
                if current_condition:
                    conditions.append(self.parse_condition(''.join(current_condition), current_negated))
                    current_condition = []
                    current_negated = False
                conditions.append(token)
            else:
                current_condition.append(token)
        
        if current_condition:
            conditions.append(self.parse_condition(''.join(current_condition), current_negated))
        
        return conditions

    def tokenize_filter(self, filter_str: str) -> List[str]:
        """Tokenize filter string respecting quotes and boolean operators"""
        filter_str = re.sub(r'([&|~])', r' \1 ', filter_str)
        try:
            tokens = shlex.split(filter_str)
        except ValueError:
            tokens = filter_str.split()
        return [token.strip() for token in tokens if token.strip()]

    def parse_condition(self, condition_str: str, is_negated: bool = False):
        """Parse individual condition like 'title=SCAS'"""
        if '=' in condition_str:
            field, value = condition_str.split('=', 1)
            return (field.strip(), '=', value.strip(), is_negated)
        else:
            raise ValueError(f"Invalid condition format: {condition_str}")

    def create_pandas_condition(self, field: str, operator: str, value: str, is_negated: bool = False):
        """Convert filter condition to pandas boolean condition"""
        field_mapping = {
            'title': 'Title',
            'agenda_desc': 'Agenda item description', 
            'source': 'Source',
            'agenda': 'Agenda item',
            'spec': 'Spec',
            'type': 'Type',
            'release': 'Release',
            'wi': 'Related WIs',
            'status': 'TDoc Status'
        }
        
        column_name = field_mapping.get(field, field)
        
        if column_name not in self.documents_df.columns:
            raise ValueError(f"Column '{column_name}' not found in DataFrame")
        
        if operator == '=':
            values = self.parse_filter_keywords(value)
            # Exact match for agenda items; string contains for free-text fields
            if field == 'agenda':
                # Convert both column and filter values to string to ensure type compatibility
                col_as_str = self.documents_df[column_name].astype(str).str.strip()
                clean_values = [str(v).strip() for v in values]
                condition = col_as_str.isin(clean_values)
            else:
                if len(values) == 1:
                    condition = self.documents_df[column_name].str.contains(values[0], case=False, na=False)
                else:
                    conditions = [self.documents_df[column_name].str.contains(val, case=False, na=False) for val in values]
                    condition = conditions[0]
                    for cond in conditions[1:]:
                        condition = condition | cond
        else:
            raise ValueError(f"Unsupported operator: {operator}")
        
        if is_negated:
            condition = ~condition
        
        return condition

    def apply_boolean_filters(self, filter_str: str) -> pd.DataFrame:
        """Apply boolean filter string to DataFrame"""
        if not filter_str.strip():
            return self.documents_df
        
        try:
            tokens = self.parse_boolean_filter(filter_str)
            
            conditions = []
            operators = []
            
            for token in tokens:
                if isinstance(token, tuple):
                    field, op, value, is_neg = token
                    condition = self.create_pandas_condition(field, op, value, is_neg)
                    conditions.append(condition)
                elif token in ['&', '|']:
                    operators.append(token)
            
            if not conditions:
                return self.documents_df
            
            result_condition = conditions[0]
            for i, operator in enumerate(operators):
                if i + 1 < len(conditions):
                    if operator == '&':
                        result_condition = result_condition & conditions[i + 1]
                    elif operator == '|':
                        result_condition = result_condition | conditions[i + 1]
            
            return self.documents_df[result_condition]
            
        except Exception as e:
            print(f"❌ Error in boolean filter: {str(e)}")
            print("💡 Using fallback simple parsing...")
            return self.apply_filters_simple_fallback(filter_str)

    def apply_filters_simple_fallback(self, filter_str: str) -> pd.DataFrame:
        """Fallback to existing simple filter logic"""
        # Parse using existing logic but make multiple keys OR instead of AND
        filters = {}
        try:
            for param in shlex.split(filter_str):  # Use shlex here too
                if '=' in param:
                    key, value = param.split('=', 1)
                    
                    if key == 'agenda':
                        filters['agenda'] = [v.strip() for v in value.split(',')]
                    elif key == 'agenda_desc':
                        filters['agenda_desc'] = value
                    elif key == 'source':
                        filters['source'] = [v.strip() for v in value.split(',')]
                    elif key == 'title':
                        filters['title'] = value
                    elif key == 'status':
                        filters['status'] = value
                    elif key == 'wi':
                        filters['wi'] = [v.strip() for v in value.split(',')]
                    elif key == 'spec':
                        filters['spec'] = [v.strip() for v in value.split(',')]
                    elif key == 'type':
                        filters['type'] = [v.strip() for v in value.split(',')]
                    elif key == 'release':
                        filters['release'] = [v.strip() for v in value.split(',')]
            
            return self.apply_filters_with_or_logic(filters)
        except Exception:
            return self.apply_filters(filters)  # Final fallback to existing method

    def apply_filters_with_or_logic(self, filters: Dict[str, Any]) -> pd.DataFrame:
        """Apply filters with OR logic between different filter keys"""
        if not filters:
            return self.documents_df
        
        conditions = []
        
        # Create conditions for each filter type
        if filters.get('agenda') and 'Agenda item' in self.documents_df.columns:
            condition = self.documents_df['Agenda item'].isin(filters['agenda'])
            conditions.append(condition)
        
        if filters.get('agenda_desc') and 'Agenda item description' in self.documents_df.columns:
            keywords = self.parse_filter_keywords(filters['agenda_desc'])
            if keywords:
                pattern = '|'.join(re.escape(kw) for kw in keywords)
                condition = self.documents_df['Agenda item description'].str.contains(pattern, case=False, na=False)
                conditions.append(condition)
        
        if filters.get('source') and 'Source' in self.documents_df.columns:
            source_pattern = '|'.join(re.escape(source) for source in filters['source'])
            condition = self.documents_df['Source'].str.contains(source_pattern, case=False, na=False)
            conditions.append(condition)
        
        if filters.get('title') and 'Title' in self.documents_df.columns:
            keywords = self.parse_filter_keywords(filters['title'])
            if keywords:
                pattern = '|'.join(re.escape(kw) for kw in keywords)
                condition = self.documents_df['Title'].str.contains(pattern, case=False, na=False)
                conditions.append(condition)
        
        # Add other filter conditions similarly...
        
        # Combine all conditions with OR
        if conditions:
            combined_condition = conditions[0]
            for condition in conditions[1:]:
                combined_condition = combined_condition | condition
            return self.documents_df[combined_condition]
        else:
            return self.documents_df

def get_sorted_df(df):
    """Return df sorted by 'Agenda item', then 'Spec', then 'TDoc'."""
    sort_cols = []
    for col in ['Agenda item', 'Spec', 'TDoc']:
        # Find correct-case column (some Excel sheets use different capitalization)
        real_col = next((c for c in df.columns if c.lower() == col.lower()), None)
        if real_col:
            sort_cols.append(real_col)
    if sort_cols:
        return df.sort_values(by=sort_cols, ascending=[True, True, True], na_position='last')
    return df

def print_banner():
    """Print application banner"""
    print("\n" + "="*70)
    print("         3GPP SA3 Meeting Document Management Tool")
    print("="*70)

def main_interactive():
    """
    Main interactive CLI for the SA3 Document Manager with FTP and BSI integration
    """
    print_banner()
    print(f"Default company: {SA3DocumentManager().my_company}")
    print("🚀 Enhanced keyword filtering with quoted strings support!")
    print("Type 'help' for available commands or 'quit' to exit.")

    manager = SA3DocumentManager()

    while True:
        try:
            command = input("\nSA3-BSI> ").strip()

            if command.lower() in ['quit', 'exit', 'q']:
                print("\n👋 Thank you for using SA3 Document Manager!")
                break

            elif command.lower() == 'help' or command == '?':
                print(f"""
Available Commands:
    list [n]                      - List available meetings via FTP (default: 20, 0 for all)
    select <meeting>              - Select meeting & auto-download index (e.g., 'select 124')
    get_index                     - Auto-detect and download Excel index file
    get_index <filename>          - Download specific index file by name
    filter                        - Show available filter options
    filter <criteria>             - Apply filters (see enhanced options below)
    filter_clear                 - Clear current filters
    show [n]                     - Show filtered results (default: 10 rows)
    table_own                    - Create table for {manager.my_company} contributions from current filter
    table_others                 - Create table for all contributions excluding {manager.my_company}
    table                        - Create table for all current filtered contributions
    download-docs [path]         - Download filtered documents via FTP
    refresh                      - Refresh meeting list from FTP server
    status                       - Show current status
    help                         - Show this help message
    quit/exit                    - Exit the application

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

BSI Integration:
    • Default company: {manager.my_company}
    • 'table_own': Shows {manager.my_company} contributions from current filter
    • 'table_others': Shows all contributions except {manager.my_company} from current filter
    • 'table': Shows all current filtered contributions
                """)

            elif command.lower().startswith('list'):
                try:
                    parts = command.split()
                    limit = 20 if len(parts) == 1 else (0 if parts[1] == '0' else int(parts[1]))

                    meetings = manager.get_available_meetings(limit=limit)
                    print(f"\n📅 Available meetings (showing {len(meetings)}):")
                    for i, meeting in enumerate(meetings, 1):
                        print(f"   {i:2}. {meeting}")
                except Exception as e:
                    print(f"❌ Error listing meetings: {str(e)}")

            elif command.lower().startswith('select '):
                meeting_id = command[7:].strip()
                if meeting_id:
                    try:
                        manager.select_meeting(meeting_id)
                    except Exception as e:
                        print(f"❌ Error selecting meeting: {str(e)}")
                else:
                    print("❌ Please specify a meeting identifier")

            elif command.lower().startswith('get_index'):
                try:
                    parts = command.split()
                    if len(parts) == 1:
                        # Auto-detect Excel file
                        manager.download_meeting_index()
                    else:
                        # User specified filename
                        custom_filename = ' '.join(parts[1:])  # Handle filenames with spaces
                        manager.download_meeting_index(custom_filename)
                except Exception as e:
                    print(f"❌ Error downloading meeting index: {str(e)}")
                    print("💡 Make sure you have selected a valid meeting with 'select <meeting>'")
                    print("💡 Or try specifying the exact filename: 'get_index <filename.xlsx>'")

            elif command.lower().startswith('filter'):
                try:
                    filter_params = command[6:].strip()
                    manager.filter_params = filter_params
                    if not filter_params:
                        try:
                            options = manager.get_filter_options()
                            for key, values in options.items():
                                if values:  # Only show categories that have data
                                    if key in ['title', 'agenda_desc']:
                                        print(f"\n{key.replace('_', ' ').title()}:")
                                        for instruction in values:
                                            print(f"  • {instruction}")
                                    else:
                                        print(f"\n{key.replace('_', ' ').title()}:")
                                        for value in values[:15]:
                                            print(f"  • {value}")
                                        if len(values) > 15:
                                            print(f"  ... and {len(values)-15} more")
                                else:
                                    print(f"\n{key.replace('_', ' ').title()}: (no data available)")
                        except Exception as e:
                            print(f"❌ Error getting filter options: {str(e)}")
                        continue
                    
                    # Check if it contains boolean operators
                    if any(op in filter_params for op in ['&', '|', '~']):
                        print(f"🔍 Applying boolean filter: {filter_params}")
                        manager.filtered_documents = manager.apply_boolean_filters(filter_params)
                    else:
                        print(f"🔍 Applying simple filter (OR logic): {filter_params}")
                        manager.filtered_documents = manager.apply_filters_simple_fallback(filter_params)
                    
                    print(f"📊 Found {len(manager.filtered_documents)} matching documents")
                    
                    if len(manager.filtered_documents) > 0:
                        # sort the filtered docs by agenda item -> spec -> tdoc num
                        manager.filtered_documents = get_sorted_df(manager.filtered_documents)
                    
                        print("\nFirst 5 results:")
                        available_cols = [col for col in ['TDoc', 'Title', 'Source', 'Agenda Item'] 
                                        if col in manager.filtered_documents.columns]
                        if available_cols:
                            print(manager.filtered_documents[available_cols].head().to_string(index=False))
                        else:
                            print(manager.filtered_documents.head()[manager.filtered_documents.columns[:4]].to_string(index=False))
                
                except Exception as e:
                    print(f"❌ Error applying filters: {str(e)}")

            elif command.lower().startswith('show'):
                try:
                    if not hasattr(manager, 'filtered_documents') or manager.filtered_documents is None:
                        print("❌ No filtered results. Please run 'filter' first.")
                        continue

                    parts = command.split()
                    rows = 10 if len(parts) == 1 else int(parts[1])

                    # Use available columns
                    preferred_cols = ['TDoc', 'Title', 'Source', 'Type', 'Agenda item']
                    available_cols = [col for col in preferred_cols if col in manager.filtered_documents.columns]
                    if not available_cols:
                        available_cols = manager.filtered_documents.columns[:5].tolist()

                    print(f"\n📊 Showing {min(rows, len(manager.filtered_documents))} of {len(manager.filtered_documents)} filtered documents:")
                    print(manager.filtered_documents[available_cols].head(rows).to_string(index=False))

                except Exception as e:
                    print(f"❌ Error showing documents: {str(e)}")

            elif command.lower() == 'table_own':
                try:
                    # Use filtered documents if available, otherwise use all documents
                    docs_to_use = manager.filtered_documents if manager.filtered_documents is not None else manager.documents_df

                    if docs_to_use is None:
                        print("❌ No document data available. Please select a meeting first (index will auto-download).")
                        continue

                    # Determine table title based on whether filters are active
                    if manager.filtered_documents is not None:
                        table_title = f"{manager.my_company} Own Contributions (from filtered results)"
                    else:
                        table_title = f"{manager.my_company} Own Contributions (all documents)"

                    markdown_content = manager.create_contribution_table(
                        docs_to_use, 
                        company_name=manager.my_company,
                        table_title=table_title
                    )
                    filename = manager.save_markdown_table(markdown_content)

                    print(f"\n📝 Created table for {manager.my_company} own contributions")
                    print(f"💾 Saved as: {filename}")

                    lines = markdown_content.split('\n')
                    preview_lines = min(8, len(lines))
                    print(f"\n📄 Preview (first {preview_lines} lines):")
                    for line in lines[:preview_lines]:
                        print(f"  {line}")
                    if len(lines) > preview_lines:
                        print("  ...")

                except Exception as e:
                    print(f"❌ Error creating own contributions table: {str(e)}")

            elif command.lower() == 'table_others':
                try:
                    # ALWAYS use filtered documents if available, otherwise use all documents
                    docs_to_use = manager.filtered_documents if manager.filtered_documents is not None else manager.documents_df

                    if docs_to_use is None:
                        print("❌ No document data available. Please select a meeting first (index will auto-download).")
                        continue

                    # Determine table title based on whether filters are active
                    if manager.filtered_documents is not None:
                        table_title = f"Other Companies' Contributions (from filtered results, excluding {manager.my_company})"
                    else:
                        table_title = f"Other Companies' Contributions (all documents, excluding {manager.my_company})"

                    markdown_content = manager.create_contribution_table(
                        docs_to_use, 
                        exclude_own=True,
                        table_title=table_title
                    )
                    filename = manager.save_markdown_table(markdown_content)

                    print(f"\n📝 Created table for other companies' contributions (excluding {manager.my_company})")
                    print(f"💾 Saved as: {filename}")

                    lines = markdown_content.split('\n')
                    preview_lines = min(8, len(lines))
                    print(f"\n📄 Preview (first {preview_lines} lines):")
                    for line in lines[:preview_lines]:
                        print(f"  {line}")
                    if len(lines) > preview_lines:
                        print("  ...")

                except Exception as e:
                    print(f"❌ Error creating others contributions table: {str(e)}")

            elif command.lower() == 'table':
                try:
                    docs_to_use = manager.filtered_documents if manager.filtered_documents is not None else manager.documents_df

                    if docs_to_use is None:
                        print("❌ No document data available. Please select a meeting first (index will auto-download).")
                        continue

                    if manager.filtered_documents is not None:
                        table_title = "Filtered Contributions"
                    else:
                        table_title = "All Contributions"

                    markdown_content = manager.create_contribution_table(
                        docs_to_use,
                        table_title=table_title
                    )
                    filename = manager.save_markdown_table(markdown_content)

                    print(f"\n📝 Created table for current document set")
                    print(f"💾 Saved as: {filename}")

                    lines = markdown_content.split('\n')
                    preview_lines = min(8, len(lines))
                    print(f"\n📄 Preview (first {preview_lines} lines):")
                    for line in lines[:preview_lines]:
                        print(f"  {line}")
                    if len(lines) > preview_lines:
                        print("  ...")

                except Exception as e:
                    print(f"❌ Error creating contributions table: {str(e)}")

            elif command.lower().startswith('download-docs'):
                try:
                    if not hasattr(manager, 'filtered_documents') or manager.filtered_documents is None or manager.filtered_documents.empty:
                        print("❌ No filtered documents. Please run 'filter' first.")
                        continue

                    parts = command.split()
                    download_path = parts[1] if len(parts) > 1 else "./downloads"

                    manager.download_documents(manager.filtered_documents, download_path)

                except Exception as e:
                    print(f"❌ Error downloading documents: {str(e)}")

            elif command.lower() == 'filter_clear':
                manager.filtered_documents = None
                print("\n🗑️  Cleared current filters")

            elif command.lower() == 'refresh':
                try:
                    manager.cached_meetings = None
                    print("\n🔄 Refreshing meeting list from FTP server...")
                    meetings = manager.get_available_meetings(use_cache=False, limit=10)
                    print(f"\n📅 Latest meetings:")
                    for i, meeting in enumerate(meetings[:10], 1):
                        print(f"   {i:2}. {meeting}")
                except Exception as e:
                    print(f"❌ Error refreshing meetings: {str(e)}")

            elif command.lower() == 'status':
                print(f"\n📊 Current Status:")
                print(f"  FTP Server: {manager.ftp_server}")
                print(f"  Base Path: {manager.base_ftp_path}")
                print(f"  My Company: {manager.my_company}")
                print(f"  Meeting: {manager.current_meeting or 'Not selected'}")
                if manager.current_meeting:
                    print(f"  Meeting FTP Path: {manager.meeting_ftp_path}")
                print(f"  Documents loaded: {len(manager.documents_df) if manager.documents_df is not None else 0}")
                filtered_count = len(manager.filtered_documents) if hasattr(manager, 'filtered_documents') and manager.filtered_documents is not None else 0
                print(f"  Filtered documents: {filtered_count}")
                cached_count = len(manager.cached_meetings) if manager.cached_meetings else 0
                print(f"  Cached meetings: {cached_count}")
                print(f"  Mode: Enhanced keyword filtering (v3.5)")

            elif command == '':
                continue

            else:
                print(f"❌ Unknown command: '{command}'. Type 'help' for available commands.")

        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except EOFError:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"❌ Unexpected error: {str(e)}")

def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='3GPP SA3 Meeting Document Management Tool v3.5 - Enhanced Keyword Filtering')
    parser.add_argument('--batch', action='store_true', help='Run in batch mode (non-interactive)')
    parser.add_argument('--meeting', help='Meeting identifier to select (will auto-download index)')
    parser.add_argument('--company', help='Company name for table generation (default: BSI)')
    parser.add_argument('--index-file', help='Custom index file name/path')
    parser.add_argument('--filter', help='filter to apply (e.g. --filter source=bsi, --filter="source=bsi&title=cool")')
    parser.add_argument('--download', nargs='?', const='.', metavar='PATH', help='Download filtered documents to specified path in batch mode (default: ./downloads)')
    
    args = parser.parse_args()

    if args.batch:
        # Batch mode for scripting
        try:
            manager = SA3DocumentManager()

            if args.meeting:
                # Meeting selection will auto-download index
                manager.select_meeting(args.meeting)

                # If custom index file specified, re-download with that file
                if args.index_file:
                    manager.download_meeting_index(args.index_file)

                company = args.company or None

                manager.filtered_documents = manager.documents_df

                if args.filter:
                    manager.filter_params = args.filter
                    manager.filtered_documents = manager.apply_boolean_filters(args.filter)
    
                markdown_content = manager.create_contribution_table(
                    manager.filtered_documents,
                    company_name=company
                )

                if args.download:
                    manager.download_documents(manager.filtered_documents, download_path=args.download)
                
                filename = manager.save_markdown_table(markdown_content)
                print(f"Created {filename}")
        except Exception as e:
            print(f"❌ Batch mode error: {str(e)}")
            sys.exit(1)
    else:
        # Interactive mode
        main_interactive()

if __name__ == "__main__":
    main()
