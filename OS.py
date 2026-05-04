import struct
import string

# --- PARAMETRII SISTEMULUI DE FIȘIERE ---
# Aceștia definesc arhitectura discului virtual. Se pot modifica pentru a scala discul.
UA = 16              # Dimensiunea unei Unități de Alocare (sector) în byți
Nr_UA = 4096         # Numărul total de Unități de Alocare de pe disc
Max_Files = 64       # Numărul maxim de fișiere ce pot fi stocate în directorul Rădăcină (ROOT)
Root_Start = Nr_UA // 8  # Indexul de start pentru zona directorului ROOT (512 în acest caz)

# --- INIȚIALIZARE DISC ---
def HDD_init(file_name, size, max_Files):
    """Creează și formatează fișierul binar care va acționa ca hard disk virtual."""
    
    # 1. Creăm un fișier gol plin cu zerouri (byte-ul \x00), simulând formatarea fizică
    with open(file_name, "wb") as HDD:
        HDD.write(b"\x00" * size)

    # 2. Construim Tabela de Alocare a Fișierelor (FAT) în memorie.
    # Stările posibile: 0 = Liber, 1 = Rezervat sistem/FAT, 2 = Ocupat de ROOT, 3 = Sfârșit de fișier (EOF), 4 = Defect
    fat_table_data = []

    # Marcăm zona de la început rezervată pentru însăși tabela FAT (umplem cu starea 1)
    for _ in range(Nr_UA // 8):
        fat_table_data.append(1)

    # Marcăm zona rezervată pentru directorul ROOT (umplem cu starea 2)
    for _ in range(max_Files):
        fat_table_data.append(2)
        
    # Restul spațiului de pe disc îl marcăm ca fiind liber (starea 0) pentru datele utilizatorului
    for i in range(Nr_UA - (Nr_UA // 8) - max_Files):
        fat_table_data.append(0)

    # 3. Scriem tabela FAT pe discul virtual proaspăt creat
    with open(file_name, "r+b") as HDD:
        start_adress = 0  # FAT-ul stă întotdeauna la începutul discului (adresa 0)
        HDD.seek(start_adress)
        
        # Convertim lista noastră Python într-un șir de byți binari ("H" înseamnă un întreg pe 2 byți/16-bit)
        binary_fat = struct.pack(f"<{len(fat_table_data)}H", *fat_table_data)
        HDD.write(binary_fat)

# Inițializăm un disc de 64KB (4096 UA * 16 byți) care suportă maxim 64 de fișiere
HDD_init("HDD.bin", 65536, 64)
print("File 'HDD.bin' has been initialized and filled.")

# --- FUNCȚII DE UTILITATE ---

def gasire_ua_libera(file_name, numar_ua):
    """Caută în tabela FAT un număr specificat de Unități de Alocare libere și le returnează indecșii."""
    indici_ua_liberi = []
    file_name.seek(0)
    
    # Citim toată tabela FAT în memorie pentru a o analiza (fiecare UA are nevoie de 2 byți în FAT)
    fat_binary = file_name.read(Nr_UA * 2)  
    
    # Parcurgem tabela FAT din 2 în 2 byți
    for i in range(0, Nr_UA * 2, 2):
        # Despachetăm valoarea binară într-un număr lizibil
        val = struct.unpack("<H", fat_binary[i : i + 2])[0] 
        
        if val == 0: # Dacă valoarea e 0, unitatea este liberă
            # Indexul real al UA-ului este i // 2
            indici_ua_liberi.append(i // 2)  
            
            # Ne oprim imediat ce am găsit destule blocuri pentru fișierul nostru
            if len(indici_ua_liberi) == numar_ua:  
                return indici_ua_liberi
                
    return None  # Returnăm None dacă discul este plin

def scriere_root(hdd_file, name, ext, size, first_ua):
    """Înregistrează metadatele unui fișier nou creat în directorul ROOT."""
    for i in range(Max_Files):
        # Calculăm locația pe disc a fiecărei intrări din ROOT
        offset = (Root_Start + i) * UA
        hdd_file.seek(offset)
        entry = hdd_file.read(UA)

        # Un prim byte de '0' indică un "slot" liber în care putem salva detaliile fișierului
        if entry[0] == 0:  
            hdd_file.seek(offset)

            # Împachetăm binar: Nume (8 byți), Extensie (3 byți), Mărime (2 byți), Prima UA (2 byți), Extra (1 byte)
            # .ljust() asigură că numele/extensia au lungimea fixă cerută adăugând spații
            binary_entry = struct.pack(
                "<8s3sHHB",
                name.encode("ascii")[:8].ljust(8),
                ext.encode("ascii")[:3].ljust(3),
                size,
                first_ua,
                0,
            )
            hdd_file.write(binary_entry)
            return True # Succes, am adăugat fișierul în ROOT
            
    return False  # Directorul ROOT este plin (s-a atins limita de 64 fișiere)

# --- COMENZI DE BAZĂ (FILE SYSTEM OPERATIONS) ---

def creare_fisier(file_name_full, content_bytes, marime):
    """Alocă spațiu, scrie datele pe disc, leagă blocurile în FAT și creează intrarea în ROOT."""
    # Separăm numele de extensie (ex: "test.txt" -> "test" și "txt")
    nume_parti = file_name_full.split(".")
    nume = nume_parti[0]
    ext = nume_parti[1] if len(nume_parti) > 1 else ""

    size = len(content_bytes)
    
    # Validare simplă pentru mărime
    if marime < size:
        print("Marimea specificata este mai mica decat continutul, nu se poate crea fisierul")
        return False
        
    else:
        # Calculăm de câte Unități de Alocare (UA) avem nevoie. Împărțire cu rotunjire în sus.
        ua_necesare = (size + UA - 1) // UA  
        if ua_necesare == 0:
            ua_necesare = 1

        with open("HDD.bin", "r+b") as hdd_file:
            # Găsim spațiu liber
            ua_chain = gasire_ua_libera(hdd_file, ua_necesare)
            if ua_chain is None:
                print("Nu exista spatiu suficient pe disk pentru a creea fisiere")
                return False
                
            # Pasul 1: Scriem conținutul propriu-zis (datele) pe disc fragmentat în "chunks"
            for i in range(ua_necesare):
                current_ua = ua_chain[i]
                hdd_file.seek(current_ua * UA)
                chunk = content_bytes[i * UA : (i + 1) * UA]
                hdd_file.write(chunk)
                
            # Pasul 2: Actualizăm FAT-ul pentru a crea un "lanț" (chain) de locații
            for i in range(ua_necesare):
                current_ua = ua_chain[i]
                hdd_file.seek(current_ua * 2) # * 2 pentru că fiecare intrare FAT are 2 byți
                
                if i == ua_necesare - 1:
                    # Este ultimul block al fișierului. Punem codul 3 (EOF - End Of File)
                    hdd_file.write(struct.pack("<H", 3))  
                else:
                    # Nu e ultimul block, deci "arătăm" spre următorul index din lanț
                    hdd_file.write(struct.pack("<H", ua_chain[i + 1]))  
                    
            # Pasul 3: Adăugăm fișierul vizibil în sistem (ROOT)
            if not scriere_root(hdd_file, nume, ext, size, ua_chain[0]):
                print("Nu exista spatiu in root pentru a adauga un nou fisier")
                return False

def delete_file(file_name_full):
    """Șterge fișierul din ROOT și eliberează unitățile sale din FAT."""
    name_parts = file_name_full.split(".")
    name = name_parts[0].ljust(8)[:8].encode("ascii")
    ext = (name_parts[1] if len(name_parts) > 1 else "").ljust(3)[:3].encode("ascii")

    with open("HDD.bin", "r+b") as hdd:
        found = False
        first_ua = -1

        # Căutăm fișierul scanând tot directorul ROOT
        for i in range(64):
            offset = (512 + i) * 16 # Locația fizică: Offset ROOT + i * Mărime Intrare
            hdd.seek(offset)
            entry = hdd.read(16)

            # Dacă numele și extensia se potrivesc...
            if entry[0:8] == name and entry[8:11] == ext:
                # Extragem locația de start a datelor
                first_ua = struct.unpack("<H", entry[13:15])[0]

                # Ștergem fișierul din ROOT suprascriind intrarea cu zerouri
                hdd.seek(offset)
                hdd.write(b"\x00" * 16)
                found = True
                break

        if not found:
            print(f"WARNING: Fisierul {file_name_full} nu exista!")
            return

        # Acum parcurgem lanțul FAT plecând de la prima UA și îl "rupem" (marcam cu 0)
        current_ua = first_ua
        while current_ua >= 576:  # 576 este începutul zonei de date efective
            hdd.seek(current_ua * 2)
            next_ua = struct.unpack("<H", hdd.read(2))[0] # Citim adresa următoare

            # Eliberăm sectorul curent punând valoarea 0
            hdd.seek(current_ua * 2)
            hdd.write(struct.pack("<H", 0))

            if next_ua == 3:  # Am atins End of File (3)
                break
            current_ua = next_ua

    print(f"Fisierul {file_name_full} a fost sters.")

def dir(cod_parametru):
    """Listează conținutul directorului ROOT. (cod 0 = doar nume; cod 1 = nume + mărime)."""
    with open("HDD.bin", "rb") as hdd:
        print("Continutul directorului ROOT:")
        for i in range(64):
            offset = (512 + i) * 16
            hdd.seek(offset)
            entry = hdd.read(16)
            
            # Ignorăm intrările goale (care încep cu byte-ul 0)
            if entry[0] != 0:  
                # Extragem și curățăm numele/extensia de caracterele \x00 (padding)
                name = entry[0:8].rstrip(b"\x00").decode("ascii")
                ext = entry[8:11].rstrip(b"\x00").decode("ascii")
                
                if cod_parametru == 0:
                    print(f"{name}.{ext}")
                elif cod_parametru == 1:
                    size = struct.unpack("<H", entry[11:13])[0]
                    print(f"{name}.{ext} - {size} bytes")

def rename(inital_name, replace_name):
    """Găsește un fișier și îi suprascrie numele din ROOT cu noul nume specificat."""
    with open("HDD.bin", "r+b") as hdd:
        found = False
        for i in range(64):
            offset = (512 + i) * 16
            hdd.seek(offset)
            entry = hdd.read(16)

            # Căutăm intrarea care se potrivește cu numele inițial
            if entry[0:8] == inital_name.ljust(8).encode("ascii"):
                hdd.seek(offset)
                # Formătăm noul nume și îl scriem peste cel vechi (păstrând extensia și restul metadatelor)
                new_name_bytes = replace_name.ljust(8).encode("ascii")
                hdd.write(new_name_bytes)
                found = True
                print(f"Fisierul {inital_name} a fost redenumit in {replace_name}.")
                break

        if not found:
            print(f"WARNING: Fisierul {inital_name} nu exista!")

def copy_file(source_name, dest_name):
    """Citește fișierul sursă bloc cu bloc și îi copiază conținutul într-un fișier nou creat."""
    with open("HDD.bin", "r+b") as hdd:
        found = False
        for i in range(64):
            offset = (512 + i) * 16
            hdd.seek(offset)
            entry = hdd.read(16)

            if entry[0:8] == source_name.ljust(8).encode("ascii"):
                # 1. Extragem metadatele necesare ale sursei
                size = struct.unpack("<H", entry[11:13])[0]
                first_ua = struct.unpack("<H", entry[13:15])[0]

                # 2. Reconstituim conținutul fișierului sursă mergând din sector în sector
                content_bytes = bytearray()
                current_ua = first_ua
                
                while current_ua >= 576:  # Cât timp suntem în zona de date
                    hdd.seek(current_ua * UA)
                    chunk = hdd.read(UA)
                    content_bytes.extend(chunk) # Adăugăm data citită în buffer
                    
                    # Ne uităm în FAT după următoarea bucată
                    hdd.seek(current_ua * 2)
                    next_ua = struct.unpack("<H", hdd.read(2))[0]
                    if next_ua == 3:  # EOF
                        break
                    current_ua = next_ua

                # 3. Creăm fișierul destinație folosind datele extrase
                creare_fisier(dest_name, content_bytes[:size], size)
                found = True
                print(f"Fisierul {source_name} a fost copiat in {dest_name}.")
                break

        if not found:
            print(f"WARNING: Fisierul {source_name} nu exista!")

def marcheaza_ua_defect(ua_index):
    """Marchează o unitate de alocare (sector) ca fiind DEFECTĂ în FAT."""
    # Protecție pentru a nu corupe sistemul (FAT + ROOT ocupă primele Root_Start + Max_Files unități)
    if ua_index < Root_Start + Max_Files:
        print("Eroare: Nu poti marca o unitate de sistem ca defecta!")
        return

    with open("HDD.bin", "r+b") as hdd_file:
        # Mergem la indexul dat (*2 pentru că un H = 2 bytes)
        hdd_file.seek(ua_index * 2)
        # Scriem codul de eroare / BAD SECTOR (4)
        hdd_file.write(struct.pack("<H", 4)) 
        print(f"Unitatea de alocare {ua_index} a fost marcata ca DEFECTA.")

# --- HANDLERE PENTRU GENERAREA DE FIȘIERE DUMMY ---

def creeare_fisier_alfa(file_name, marime):
    """Creează un fișier de test plin cu litere recurente (a-z)."""
    alfabet = string.ascii_lowercase  
    repetari = (marime // len(alfabet)) + 1  
    content = (alfabet * repetari)[:marime] # Trunchiem la mărimea exactă cerută
    creare_fisier(file_name, content.encode("ascii"), marime)

def creeare_fisier_num(file_name, marime):
    """Creează un fișier de test plin cu cifre recurente (0-9)."""
    cifre = string.digits  
    repetari = (marime // len(cifre)) + 1  
    content = (cifre * repetari)[:marime]
    creare_fisier(file_name, content.encode("ascii"), marime)

def creeare_fisier_hexa(file_name, marime):
    """Creează un fișier de test plin cu caractere hexazecimale."""
    hex_chars = string.hexdigits[:16]  
    repetari = (marime // len(hex_chars)) + 1  
    content = (hex_chars * repetari)[:marime]
    creare_fisier(file_name, content.encode("ascii"), marime)

# --- INTERFAȚA CU UTILIZATORUL (CLI) ---

def bucla_principla():
    """Shell-ul sistemului de operare virtual."""
    print("Welcome to PyramidOS! The commands you can use are :" \
    "\n- create <file_name> <size> -ALFA/NUM/HEXA" \
    "\n- delete <file_name>" \
    "\n- dir [-a]" \
    "\n- rename <initial_name> <replace_name>" 
    "\n- copy <source_name> <dest_name>" \
    "\n- badsector <ua_index>" \
    "\n- exit"
    )
    
    # Loop infinit de ascultare comenzi
    while True:
        command = input("PyramidOS > ")
        content = command.split()
        
        if not content: # Previne crash dacă utilizatorul dă doar Enter
            continue
            
        if content[0] == "create":
            if content[3] == "-ALFA":
                creeare_fisier_alfa(content[1], int(content[2]))
            elif content[3] == "-NUM":
                creeare_fisier_num(content[1], int(content[2]))
            elif content[3] == "-HEXA":
                creeare_fisier_hexa(content[1], int(content[2]))
        elif content[0] == "delete":
            delete_file(content[1])
        elif content[0] == "dir":
            if len(content) > 1 and content[1] == "-a":
                dir(1) # Listare cu mărimi
            else:
                dir(0) # Listare simplă
        elif content[0] == "rename":
            rename(content[1], content[2])
        elif content[0] == "copy":
            copy_file(content[1], content[2])
        elif content[0] == "badsector":
            marcheaza_ua_defect(int(content[1]))
        elif content[0] == "exit":
            print("Exiting...")
            break
        else:
            print("Unknown command. Please enter 'create', 'delete', dir , rename , copy , badsector or 'exit'.")

# Punctul de intrare în program
if __name__ == "__main__":
    bucla_principla()