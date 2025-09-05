# FileMoverGUI

A graphical utility for batch copying of files and directories to multiple remote servers using a list of IP addresses. It supports two distinct transfer modes: **Robocopy** (for Windows environments) and **SSH (SFTP)** for cross-platform compatibility.

---

## Features

-   **Batch Processing**: Transfer files to a large number of servers in a single operation.
-   **Dual Transfer Modes**:
    -   **Robocopy**: Utilizes the robust and efficient Robocopy tool for Windows-native file transfers.
    -   **SSH (SFTP)**: Provides secure, cross-platform file transfers using password or key-based authentication.
-   **Host Validation**: Automatically pings each host to check for availability before initiating a transfer.
-   **Flexible Exclusions**: Specify files and directories to exclude from the copy process.
-   **Detailed Logging**: Real-time logging in the UI and a persistent log file (`file_mover_history.log`) for auditing.
-   **Non-Blocking UI**: The application interface remains responsive during file transfer operations thanks to asynchronous processing.

---

## Requirements

-   Python 3.x
-   Required libraries: `PyQt5`, `paramiko`

---

## Installation & Usage

1.  **Clone the repository:**
    ```bash
    git clone [https://github.com/safehome85/FileMoverGUI.git](https://github.com/safehome85/FileMoverGUI.git)
    cd FileMoverGUI
    ```

2.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

3.  **Run the application:**
    ```bash
    python FileMoverGUI.py 
    ```

### How to Use

1.  Enter the target IP addresses in the text area, one per line.
2.  Select the desired transfer method: **Robocopy** or **SSH**.
3.  If using SSH, provide the necessary authentication credentials (username, password/SSH key, port).
4.  Specify the **Source Directory** on your local machine.
5.  Specify the **Destination Directory** on the remote servers.
6.  (Optional) Add any directories or files to exclude from the transfer.
7.  Click **Start Copying** to begin the process.
8.  Monitor the progress in the execution log window.
