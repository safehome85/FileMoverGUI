import re
import subprocess
import time
import os
import locale
from datetime import datetime
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel, QLineEdit, QTextEdit,
    QPushButton, QProgressBar, QFileDialog, QMessageBox, QHBoxLayout, QRadioButton, QButtonGroup,
    QGroupBox, QGridLayout, QSpacerItem, QSizePolicy
)
from PyQt5.QtGui import QFont, QTextCursor, QIcon
from PyQt5.QtCore import Qt, QThread, pyqtSignal
import paramiko

# --- Constants ---
LOG_FILENAME = "file_mover_history.log"
ICON_FILENAME = "icon.png"

# --- Utility Functions ---
def is_valid_ip(ip):
    """Validate an IP address format."""
    pattern = r"^(25[0-5]|2[0-4][0-9]|1[0-9]{1,2}|[1-9]?[0-9])(\.(25[0-5]|2[0-4][0-9]|1[0-9]{1,2}|[1-9]?[0-9])){3}$"
    return re.match(pattern, ip) is not None

def ping_host(ip):
    """Check if a host is reachable via ping."""
    param = '-n' if os.name == 'nt' else '-c'
    command = ['ping', param, '1', '-w', '1000', ip]
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False

# --- Worker Thread for Copying ---
class CopyWorker(QThread):
    progress = pyqtSignal(int)
    log = pyqtSignal(str)
    completed = pyqtSignal()
    failedIPs = pyqtSignal(list)

    def __init__(self, ip_list, source, destination, exclude_dirs, exclude_files, method, ssh_credentials=None):
        super().__init__()
        self.ip_list = ip_list
        self.source = source
        self.destination = destination
        self.exclude_dirs = exclude_dirs
        self.exclude_files = exclude_files
        self.method = method
        self.ssh_credentials = ssh_credentials
        self.failed_ips = set()

    def run(self):
        total_ips = len(self.ip_list)
        processed_ips = 0

        try:
            log_file = open(LOG_FILENAME, "a", encoding="utf-8")
        except IOError as e:
            self.log.emit(f"[ERROR] Could not open log file {LOG_FILENAME}: {e}")
            self.completed.emit()
            return

        self.log.emit("===== Starting file copy process =====\n")
        for ip in self.ip_list:
            if not is_valid_ip(ip):
                self.log_and_write(log_file, ip, "Error", "Invalid IP format")
                self.failed_ips.add(ip)
                processed_ips += 1
                self.progress.emit(int((processed_ips / total_ips) * 100))
                continue

            if not ping_host(ip):
                self.log_and_write(log_file, ip, "Error", "Host is not reachable")
                self.failed_ips.add(ip)
                processed_ips += 1
                self.progress.emit(int((processed_ips / total_ips) * 100))
                continue

            if self.method == 'robocopy':
                self.handle_robocopy(ip, log_file)
            elif self.method == 'ssh':
                self.handle_ssh(ip, log_file)

            processed_ips += 1
            self.progress.emit(int((processed_ips / total_ips) * 100))

        log_file.close()
        self.log.emit("===== Copy process finished =====\n")
        self.failedIPs.emit(list(self.failed_ips))
        self.completed.emit()

    def handle_robocopy(self, ip, log_file):
        dest_path = self.destination.replace("{ip}", ip)
        if not dest_path.startswith("\\\\"):
            dest_path = f"\\\\{ip}\\{self.destination}"

        exclude_dirs_str = " ".join([f'/XD "{d}"' for d in self.exclude_dirs])
        exclude_files_str = " ".join([f'/XF "{f}"' for f in self.exclude_files])
        cmd = f'robocopy "{self.source}" "{dest_path}" /E /Z /R:3 /W:5 {exclude_dirs_str} {exclude_files_str}'

        self.log.emit(f"[INFO] Executing command:\n{cmd}\n")

        result = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        
        # Use system's preferred encoding, fallback to utf-8
        encoding = locale.getpreferredencoding(False) or 'utf-8'
        stdout = result.stdout.decode(encoding, errors='ignore')
        stderr = result.stderr.decode(encoding, errors='ignore')

        # Robocopy return codes 0-3 are considered success (some files were copied)
        if result.returncode <= 3:
            self.log_and_write(log_file, ip, "Success", f"Copying finished. Return code: {result.returncode}")
            self.log.emit(f"[INFO] Result:\n{stdout}\n")
        else:
            self.log_and_write(log_file, ip, "Error", f"Return code: {result.returncode}")
            self.log.emit(f"[ERROR] Execution error:\n{stderr}\n")
            self.failed_ips.add(ip)

    def handle_ssh(self, ip, log_file):
        if not self.ssh_credentials:
            self.log_and_write(log_file, ip, "Error", "SSH credentials not provided for SSH method.")
            self.failed_ips.add(ip)
            return

        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            port = self.ssh_credentials.get('port', 22)
            username = self.ssh_credentials.get('username')
            
            if self.ssh_credentials.get('use_key'):
                key_path = self.ssh_credentials.get('key_path')
                if not key_path:
                    raise ValueError("SSH key path not provided when 'use_key' is selected.")
                key = paramiko.RSAKey.from_private_key_file(key_path)
                ssh.connect(hostname=ip, port=port, username=username, pkey=key, timeout=10)
            else:
                password = self.ssh_credentials.get('password')
                ssh.connect(hostname=ip, port=port, username=username, password=password, timeout=10)
            
            sftp = ssh.open_sftp()
            self.log.emit(f"[INFO] Starting SSH file transfer to {ip}\n")
            
            remote_dest_path = self.destination.replace("{ip}", ip)
            self.upload_directory(sftp, self.source, remote_dest_path)

            sftp.close()
            ssh.close()
            self.log_and_write(log_file, ip, "Success", "Files successfully transferred via SSH")
        except Exception as e:
            self.log_and_write(log_file, ip, "Error", f"SSH error: {str(e)}")
            self.failed_ips.add(ip)

    def upload_directory(self, sftp, local_path, remote_path):
        if not self.path_exists(sftp, remote_path):
            try:
                sftp.mkdir(remote_path)
            except IOError as e:
                self.log.emit(f"[ERROR] Could not create remote directory {remote_path}: {e}\n")
                return

        for item in os.listdir(local_path):
            local_item = os.path.join(local_path, item)
            remote_item = os.path.join(remote_path, item).replace('\\', '/')

            if os.path.basename(local_item) in self.exclude_dirs:
                continue
            
            if os.path.isdir(local_item):
                self.upload_directory(sftp, local_item, remote_item)
            else:
                if os.path.basename(local_item) in self.exclude_files:
                    continue
                try:
                    sftp.put(local_item, remote_item)
                    self.log.emit(f"[INFO] Transferred file: {local_item} -> {remote_item}\n")
                except Exception as e:
                    self.log.emit(f"[ERROR] Failed to transfer file {local_item}: {str(e)}\n")

    def path_exists(self, sftp, path):
        try:
            sftp.stat(path)
            return True
        except IOError:
            return False

    def log_and_write(self, log_file, ip, status, message):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] | IP: {ip} | Status: {status} | Message: {message}\n"
        log_file.write(log_entry)
        self.log.emit(log_entry)

# --- Main Application Window ---
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("File Mover GUI")
        self.setGeometry(200, 100, 900, 700)
        try:
            if os.path.exists(ICON_FILENAME):
                self.setWindowIcon(QIcon(ICON_FILENAME))
        except Exception as e:
            print(f"Could not load icon: {e}")


        self.central_widget = QWidget(self)
        self.setCentralWidget(self.central_widget)

        main_layout = QVBoxLayout(self.central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # IP Addresses Input
        ip_group = QGroupBox("IP Addresses")
        ip_layout = QVBoxLayout(ip_group)
        self.ip_input = QTextEdit(self)
        self.ip_input.setPlaceholderText("Enter IP addresses (e.g., 192.0.2.10) - one per line")
        self.ip_input.setFont(QFont("Segoe UI", 10))
        ip_layout.addWidget(self.ip_input)
        main_layout.addWidget(ip_group)

        # Transfer Method
        method_group_box = QGroupBox("Transfer Method")
        method_layout = QHBoxLayout(method_group_box)
        self.robocopy_radio = QRadioButton("Robocopy (Windows Only)")
        self.robocopy_radio.setChecked(True)
        self.ssh_radio = QRadioButton("SSH (SFTP)")
        self.method_group = QButtonGroup()
        self.method_group.addButton(self.robocopy_radio)
        self.method_group.addButton(self.ssh_radio)
        method_layout.addWidget(self.robocopy_radio)
        method_layout.addWidget(self.ssh_radio)
        method_layout.addStretch()
        method_group_box.setLayout(method_layout)
        main_layout.addWidget(method_group_box)

        # SSH Credentials
        self.ssh_widget = QGroupBox("SSH Credentials")
        ssh_layout = QGridLayout(self.ssh_widget)
        self.ssh_username_input = QLineEdit(self)
        self.ssh_username_input.setPlaceholderText("SSH Username")
        ssh_layout.addWidget(QLabel("Username:"), 0, 0)
        ssh_layout.addWidget(self.ssh_username_input, 0, 1)
        self.ssh_password_input = QLineEdit(self)
        self.ssh_password_input.setPlaceholderText("SSH Password")
        self.ssh_password_input.setEchoMode(QLineEdit.Password)
        ssh_layout.addWidget(QLabel("Password:"), 1, 0)
        ssh_layout.addWidget(self.ssh_password_input, 1, 1)
        self.ssh_key_input = QLineEdit(self)
        self.ssh_key_input.setPlaceholderText("Path to SSH Private Key (optional)")
        ssh_key_button = QPushButton("Browse...")
        ssh_key_button.clicked.connect(self.browse_ssh_key)
        ssh_key_layout = QHBoxLayout()
        ssh_key_layout.addWidget(self.ssh_key_input)
        ssh_key_layout.addWidget(ssh_key_button)
        ssh_layout.addWidget(QLabel("SSH Key File:"), 2, 0)
        ssh_layout.addLayout(ssh_key_layout, 2, 1)
        self.ssh_port_input = QLineEdit(self)
        self.ssh_port_input.setText("22")
        ssh_layout.addWidget(QLabel("Port:"), 3, 0)
        ssh_layout.addWidget(self.ssh_port_input, 3, 1)
        self.ssh_widget.setLayout(ssh_layout)
        self.ssh_widget.setVisible(False)
        main_layout.addWidget(self.ssh_widget)
        self.robocopy_radio.toggled.connect(self.toggle_transfer_method)

        # Source Path
        source_group = QGroupBox("Source Directory")
        source_layout = QHBoxLayout(source_group)
        self.source_input = QLineEdit(self)
        self.source_input.setPlaceholderText("Example: C:\\SourceFolder")
        source_button = QPushButton("Browse...")
        source_button.clicked.connect(self.browse_source)
        source_layout.addWidget(self.source_input)
        source_layout.addWidget(source_button)
        source_group.setLayout(source_layout)
        main_layout.addWidget(source_group)

        # Destination Path
        dest_group = QGroupBox("Destination Directory")
        dest_layout = QHBoxLayout(dest_group)
        self.dest_input = QLineEdit(self)
        self.dest_input.setPlaceholderText("Example: Shared\\Folder or /home/user/target")
        dest_button = QPushButton("Browse...")
        dest_button.clicked.connect(self.browse_destination)
        dest_layout.addWidget(self.dest_input)
        dest_layout.addWidget(dest_button)
        dest_group.setLayout(dest_layout)
        main_layout.addWidget(dest_group)

        # Exclusions
        exclude_group = QGroupBox("Exclusions")
        exclude_layout = QGridLayout(exclude_group)
        self.exclude_dirs_input = QTextEdit(self)
        self.exclude_dirs_input.setPlaceholderText("Enter directories to exclude (one per line)")
        exclude_layout.addWidget(QLabel("Exclude Directories:"), 0, 0)
        exclude_layout.addWidget(self.exclude_dirs_input, 0, 1)
        self.exclude_files_input = QTextEdit(self)
        self.exclude_files_input.setPlaceholderText("Enter files to exclude (one per line)")
        exclude_layout.addWidget(QLabel("Exclude Files:"), 1, 0)
        exclude_layout.addWidget(self.exclude_files_input, 1, 1)
        exclude_group.setLayout(exclude_layout)
        main_layout.addWidget(exclude_group)

        # Start Button
        self.start_button = QPushButton("Start Copying", self)
        self.start_button.setFont(QFont("Segoe UI", 12, QFont.Bold))
        self.start_button.clicked.connect(self.start_processing)
        main_layout.addWidget(self.start_button)

        # Log and Progress
        log_group = QGroupBox("Execution Log")
        log_layout = QVBoxLayout(log_group)
        self.log_output = QTextEdit(self)
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFont("Courier New", 10))
        log_layout.addWidget(self.log_output)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setValue(0)
        log_layout.addWidget(self.progress_bar)
        log_group.setLayout(log_layout)
        main_layout.addWidget(log_group)

        self.apply_styles()

    def apply_styles(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background-color: #f0f0f0; }
            QGroupBox {
                font: bold 11pt \"Segoe UI\";
                border: 1px solid #cccccc;
                border-radius: 5px;
                margin-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 5px;
            }
            QLabel, QRadioButton { font: 10pt \"Segoe UI\"; }
            QLineEdit, QTextEdit {
                border: 1px solid #cccccc;
                border-radius: 4px;
                padding: 5px;
                font: 10pt \"Segoe UI\";
            }
            QPushButton {
                font: 10pt \"Segoe UI\";
                padding: 5px;
            }
            #start_button {
                font: bold 12pt \"Segoe UI\";
                background-color: #4CAF50;
                color: white;
                padding: 10px;
                border-radius: 5px;
            }
            #start_button:hover { background-color: #45a049; }
            QProgressBar {
                height: 20px;
                border: 1px solid #cccccc;
                border-radius: 5px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
                width: 1px;
            }
        """)
        self.start_button.setObjectName("start_button")


    def toggle_transfer_method(self):
        self.ssh_widget.setVisible(self.ssh_radio.isChecked())

    def log_message(self, message):
        self.log_output.append(message)
        self.log_output.moveCursor(QTextCursor.End)

    def update_progress(self, value):
        self.progress_bar.setValue(value)

    def processing_completed(self):
        QMessageBox.information(self, "Completed", "Copying process finished.")
        self.start_button.setEnabled(True)

    def show_failed_ips(self, failed_ip_list):
        if failed_ip_list:
            msg = "Failed to copy to the following IPs:\n" + "\n".join(sorted(failed_ip_list))
            QMessageBox.warning(self, "Copying Errors", msg)

    def start_processing(self):
        ip_list = [ip.strip() for ip in self.ip_input.toPlainText().splitlines() if ip.strip()]
        if not ip_list:
            QMessageBox.critical(self, "Error", "Please enter at least one IP address.")
            return

        source = self.source_input.text().strip()
        destination = self.dest_input.text().strip()
        exclude_dirs = [d.strip() for d in self.exclude_dirs_input.toPlainText().splitlines() if d.strip()]
        exclude_files = [f.strip() for f in self.exclude_files_input.toPlainText().splitlines() if f.strip()]

        if not source or not os.path.isdir(source):
            QMessageBox.critical(self, "Error", "Please provide a valid source directory.")
            return

        if not destination:
            QMessageBox.critical(self, "Error", "Please provide a destination directory.")
            return

        method = 'robocopy'
        ssh_credentials = None
        if self.ssh_radio.isChecked():
            method = 'ssh'
            username = self.ssh_username_input.text().strip()
            password = self.ssh_password_input.text().strip()
            key_path = self.ssh_key_input.text().strip()
            port_str = self.ssh_port_input.text().strip()

            if not username:
                QMessageBox.critical(self, "Error", "Please enter an SSH Username.")
                return
            if not password and not key_path:
                QMessageBox.critical(self, "Error", "Please provide an SSH Password or an SSH Key File.")
                return
            if key_path and not os.path.isfile(key_path):
                QMessageBox.critical(self, "Error", "SSH Key File does not exist.")
                return
            try:
                port = int(port_str)
            except ValueError:
                QMessageBox.critical(self, "Error", "SSH Port must be a number.")
                return

            ssh_credentials = {
                'username': username, 'password': password, 'key_path': key_path,
                'use_key': bool(key_path), 'port': port
            }

        self.start_button.setEnabled(False)
        self.worker = CopyWorker(ip_list, source, destination, exclude_dirs, exclude_files, method, ssh_credentials)
        self.worker.log.connect(self.log_message)
        self.worker.progress.connect(self.update_progress)
        self.worker.completed.connect(self.processing_completed)
        self.worker.failedIPs.connect(self.show_failed_ips)
        self.worker.start()

    def browse_source(self):
        directory = QFileDialog.getExistingDirectory(self, "Select Source Directory", "")
        if directory:
            self.source_input.setText(directory)

    def browse_destination(self):
        directory = QFileDialog.getExistingDirectory(self, "Select Destination Directory", "")
        if directory:
            self.dest_input.setText(directory)

    def browse_ssh_key(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Select SSH Key File", "", "Key Files (*.pem *.ppk *.key);;All Files (*)")
        if file_path:
            self.ssh_key_input.setText(file_path)

# --- Main Execution ---
if __name__ == "__main__":
    import sys
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
