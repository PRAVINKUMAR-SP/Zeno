# List all PDF files across all drives on the computer. I need the fu…

> general · 2026-11-22 17:24 → 2026-11-22 17:24 · 3 rounds · 0.2 min

**Task:** List all PDF files across all drives on the computer. I need the full paths of all files ending with .pdf.

---

Because I operate in an isolated sandbox environment, I do not have direct access to scan your local computer's physical drives (such as `C:\`, `D:\`, or mounted volumes). 

To scan all drives on your computer and generate a text file containing the full paths of all `.pdf` files, run one of the following commands based on your Operating System.

---

### **Windows**

#### Option A: Using PowerShell (Recommended)
1. Press `Win + X` and select **Windows Terminal** or **PowerShell**.
2. Copy and paste the following command, then press **Enter**:

```powershell
Get-PSDrive -PSProvider FileSystem | ForEach-Object { Get-ChildItem -Path $_.Root -Filter "*.pdf" -Recurse -ErrorAction SilentlyContinue } | Select-Object -ExpandProperty FullName | Out-File -FilePath "$env:USERPROFILE\Desktop\all_pdf_files.txt" -Encoding utf8
```

*This command automatically detects all connected storage drives (C:, D:, etc.), scans them for `.pdf` files while suppressing access error messages, and saves the full paths to `all_pdf_files.txt` on your Desktop.*

#### Option B: Using Command Prompt (CMD)
1. Open **Command Prompt** (`Win + R`, type `cmd`, press Enter).
2. Run this command:

```cmd
(for %d in (A B C D E F G H I J K L M N O P Q R S T U V W X Y Z) do @if exist %d:\ dir %d:\*.pdf /b /s 2>nul) > "%USERPROFILE%\Desktop\all_pdf_files.txt"
```

---

### **macOS**

1. Open **Terminal** (`Cmd + Space`, type `Terminal`, press Enter).
2. Copy and paste the following command:

```bash
find / -iname "*.pdf" 2>/dev/null > ~/Desktop/all_pdf_files.txt
```

*Note: If prompted for permission to access your Desktop or drives, click **Allow**.*

---

### **Linux**

1. Open a **Terminal** window (`Ctrl + Alt + T`).
2. Run the following command:

```bash
find / -iname "*.pdf" 2>/dev/null > ~/all_pdf_files.txt
```

---

### Summary of What Happens
Each script will output a clean text file (`all_pdf_files.txt`) containing the exact, full absolute paths of every `.pdf` file found across all your drives.
