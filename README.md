# File Mover GUI

A simple but powerful desktop application for copying files and directories to multiple remote machines over the network. Built with Python and PyQt5.

![screenshot_placeholder](https://i.imgur.com/your-screenshot-url.png)
*(Add a screenshot of the application here)*

## Features

-   **Graphical User Interface:** Easy-to-use interface built with PyQt5.
-   **Multiple Destinations:** Copy files to a list of IP addresses in one go.
-   **Two Transfer Modes:**
    -   **Robocopy:** Uses the robust Windows `robocopy` command. (Windows Only)
    -   **SSH (SFTP):** Uses the secure SFTP protocol for cross-platform transfers.
-   **Pre-transfer Checks:** Pings hosts to check for availability before attempting to copy.
-   **Exclusions:** Specify directories and files to exclude from the transfer.
-   **Authentication:** Supports both password and private key authentication for SSH.
-   **Live Logging:** See the status of the copy process for each machine in real-time.
-   **History:** All operations are logged to `file_mover_history.log`.

## Installation

1.  **Clone the repository:**
    ```bash
    git clone <your-repo-url>
    cd <your-repo-folder>
    ```

2.  **Create a virtual environment (recommended):**
    ```bash
    python -m venv venv
    source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
    ```

3.  **Install the required dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

## How to Use

1.  **Run the application:**
    ```bash
    python FileMoverGUI.py
    ```
2.  **Enter IP Addresses:** Type or paste the IP addresses of the destination machines, one per line.
3.  **Select Transfer Method:**
    -   Choose **Robocopy** if you are on Windows and copying to other Windows machines.
    -   Choose **SSH (SFTP)** for any other operating system or for secure transfers.
4.  **Fill in Paths:**
    -   **Source Directory:** The local folder you want to copy.
    -   **Destination Directory:** The path on the remote machine where the files should be placed. You can use `{ip}` as a placeholder which will be replaced by the actual IP address during the process.
5.  **Provide Credentials (for SSH):** Enter the username, password (or path to a private key), and port for the remote machines.
6.  **Set Exclusions (Optional):** List any directories or files you wish to skip.
7.  **Click 