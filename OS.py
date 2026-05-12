import struct
import string


UA = 16              # Dimensiunea unei Unități de Alocare (sector) în byți
Nr_UA = 4096         # Numărul total de Unități de Alocare de pe disc
Max_Files = 64       # Numărul maxim de fișiere ce pot fi stocate în directorul Rădăcină (ROOT)
Root_Start = Nr_UA // 8 + Max_Files  # Indexul de start pentru zona directorului ROOT (512 în acest caz)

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
HDD_init("HDD.bin", 65536, Max_Files)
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
                name.encode("ascii").ljust(8)[:8],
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
    # Trunchiere nume pentru a respecta formatul 
    if len(nume) > 8 or len(ext) > 3:
        nume = nume[:8]
        ext = ext[:3]
        print(f"WARNING: Numele sau exstensia sunt prea lungi! Va fi salvat ca '{nume}.{ext}' (format 8.3).")

    size = len(content_bytes)
    
    # Validare simplă pentru mărime
    if marime < size:
        print("Marimea specificata este mai mica decat continutul, nu se poate crea fisierul")
        return False
        
    else:
        with open("HDD.bin", "r+b") as hdd_file:
            # Verificăm dacă există deja un fișier cu același nume în ROOT
            for i in range(Max_Files):
                offset = (Root_Start + i) * UA
                hdd_file.seek(offset)
                entry = hdd_file.read(UA)

                if entry[0:8] == nume.encode("ascii").ljust(8)[:8] and entry[8:11] == ext.encode("ascii").ljust(3)[:3]:
                    print(f"WARNING: Fisierul {file_name_full} exista deja!")
                    return False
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
            return True #Succes

def delete_file(file_name_full):
    """Șterge fișierul din ROOT și eliberează unitățile sale din FAT."""
    name_parts = file_name_full.split(".")
    name = name_parts[0].ljust(8)[:8].encode("ascii")
    ext = (name_parts[1] if len(name_parts) > 1 else "").ljust(3)[:3].encode("ascii")

    with open("HDD.bin", "r+b") as hdd:
        found = False
        first_ua = -1

        # Căutăm fișierul scanând tot directorul ROOT
        for i in range(Max_Files):
            offset = (Nr_UA//8 + i) * UA # Locația fizică: Offset ROOT + i * Mărime Intrare
            hdd.seek(offset)
            entry = hdd.read(UA)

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
        for i in range(Max_Files):
            offset = (Nr_UA//8 + i) * 16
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

def rename(inital_name_full, replace_name_full):
    """Redenumeste un fisier existent"""
    
    # 1. WARNING: Noul nume este identic cu cel vechi
    if inital_name_full == replace_name_full:
        print(f"WARNING: Fisierul se numeste deja '{replace_name_full}'.")
        return

    # 2. WARNING: Format invalid (prea multe puncte, ex: file.txt.doc)
    if replace_name_full.count('.') > 1:
        print("WARNING: Noul nume contine prea multe extensii (maxim o extensie permisa)!")
        return

    # 3. WARNING: Nume de baza gol (ex: .txt)
    new_parts = replace_name_full.split(".")
    if len(new_parts[0]) == 0:
        print("WARNING: Fisierul trebuie sa aiba un nume de baza (nu poate incepe cu punct)!")
        return

    # 4. WARNING: Depasirea limitei de caractere 
    if len(new_parts[0]) > 8:
        print(f"WARNING: Numele '{new_parts[0]}' depaseste limita maxima de 8 caractere!")
        return
    if len(new_parts) > 1 and len(new_parts[1]) > 3:
        print(f"WARNING: Extensia '{new_parts[1]}' depaseste limita maxima de 3 caractere!")
        return

    # Parsam si formatam numele vechi
    old_parts = inital_name_full.split(".")
    old_name = old_parts[0].encode("ascii").ljust(8)[:8]
    old_ext = (old_parts[1] if len(old_parts) > 1 else "").encode("ascii").ljust(3)[:3]

    # Formatam numele nou 
    new_name = new_parts[0].encode("ascii").ljust(8)[:8]
    new_ext = (new_parts[1] if len(new_parts) > 1 else "").encode("ascii").ljust(3)[:3]

    with open("HDD.bin", "r+b") as hdd:
        # 5. WARNING: Verificam daca noul nume este deja luat
        for i in range(Max_Files):
            offset = (Root_Start + i) * 16
            hdd.seek(offset)
            entry = hdd.read(16)
            
            # Verificam ca intrarea sa nu fie goala (entry[0] != 0)
            if entry[0] != 0 and entry[0:8] == new_name and entry[8:11] == new_ext:
                print(f"WARNING: Un fisier cu numele '{replace_name_full}' exista deja pe disc!")
                return

       # Cautam fisierul vechi si il actualizam (daca exista)
        found = False
        for i in range(Max_Files):
            offset = (Root_Start + i) * 16
            hdd.seek(offset)
            entry = hdd.read(16)

            if entry[0] != 0 and entry[0:8] == old_name and entry[8:11] == old_ext:
                hdd.seek(offset)
                hdd.write(new_name + new_ext)
                found = True
                print(f"Fisierul '{inital_name_full}' a fost redenumit in '{replace_name_full}'.")
                break

        if not found:
            print(f"WARNING: Fisierul '{inital_name_full}' nu a putut fi gasit!")
def copy_file(source_name):
    """Copiaza un fisier generand automat un nume nou, protejat impotriva edge case-urilor."""
    
    # 1. WARNING: Verificam daca fisierul sursa exista si il citim
    content_bytes = citire_fisier(source_name)
    if content_bytes is None:
        # Functia citire_fisier printeaza deja un warning daca nu il gaseste
        return
        
    marime = len(content_bytes)

    # 2. WARNING: Verificam daca avem destul spatiu pe disc (FAT)
    ua_necesare = (marime + UA - 1) // UA
    if ua_necesare == 0:
        ua_necesare = 1
        
    with open("HDD.bin", "rb") as hdd:
        # Refolosim functia de gasire pentru a simula alocarea
        if gasire_ua_libera(hdd, ua_necesare) is None:
            print(f"WARNING: Nu exista spatiu suficient pe disc ({ua_necesare} UA necesare) pentru a copia fisierul!")
            return

    # 3. WARNING: Verificam daca directorul ROOT este plin
    with open("HDD.bin", "rb") as hdd:
        root_full = True
        for i in range(Max_Files):
            offset = (Root_Start + i) * 16
            hdd.seek(offset)
            # Un byte de 0 inseamna ca am gasit un slot liber
            if hdd.read(1)[0] == 0:
                root_full = False
                break
        
        if root_full:
            print("WARNING: Directorul ROOT este plin (maxim 64 fisiere). Nu se pot crea copii!")
            return

    # Separam numele si extensia
    name_parts = source_name.split(".")
    orig_name = name_parts[0]
    ext = name_parts[1] if len(name_parts) > 1 else ""

    copy_number = 1
    new_file_name_full = ""
    
    # 4. Generarea numelui si WARNING pentru limita de copii
    with open("HDD.bin", "rb") as hdd:
        # Setam o limita maxima de copii (999) pentru a preveni un infinite loop
        while copy_number < 1000:
            suffix = f"({copy_number})"
            max_name_len = 8 - len(suffix)
            
            # Daca sufixul e atat de lung incat nu mai lasa loc pentru numele de baza
            if max_name_len <= 0:
                print("WARNING: Numele fisierului nu mai suporta sufixe de copiere!")
                return
                
            new_name = orig_name[:max_name_len] + suffix
            new_name_bytes = new_name.encode("ascii").ljust(8)[:8]
            ext_bytes = ext.encode("ascii").ljust(3)[:3]
            
            exists = False
            for i in range(Max_Files):
                offset = (Root_Start + i) * 16
                hdd.seek(offset)
                entry = hdd.read(16)
                
                # entry[0] != 0 asigura ca nu comparam cu intrari goale
                if entry[0] != 0 and entry[0:8] == new_name_bytes and entry[8:11] == ext_bytes:
                    exists = True
                    break
                    
            if not exists:
                new_file_name_full = f"{new_name}.{ext}" if ext else new_name
                break
                
            copy_number += 1
        else:
            # Daca bucla while se termina fara break (am ajuns la 1000)
            print(f"WARNING: S-a atins limita maxima de copii (999) pentru fisierul '{orig_name}'.")
            return

    # 5. Totul este validat. 
    if creare_fisier(new_file_name_full, content_bytes, marime):
        print(f"Fisierul '{source_name}' a fost copiat ca '{new_file_name_full}'.")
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

def citire_fisier(file_name_full):
    """Citește conținutul unui fișier specificat și îl returnează ca bytes."""
    name_parts = file_name_full.split(".")
    name = name_parts[0].ljust(8)[:8].encode("ascii")
    ext = (name_parts[1] if len(name_parts) > 1 else "").ljust(3)[:3].encode("ascii")

    with open("HDD.bin", "rb") as hdd:
        for i in range(Max_Files):
            offset = (Root_Start + i) * 16
            hdd.seek(offset)
            entry = hdd.read(UA)

            if entry[0:8] == name and entry[8:11] == ext:
                size = struct.unpack("<H", entry[11:13])[0]
                first_ua = struct.unpack("<H", entry[13:15])[0]

                content_bytes = bytearray()
                current_ua = first_ua
                
                while current_ua >= 576:
                    hdd.seek(current_ua * UA)
                    chunk = hdd.read(UA)
                    content_bytes.extend(chunk)
                    
                    hdd.seek(current_ua * 2)
                    next_ua = struct.unpack("<H", hdd.read(2))[0]
                    if next_ua == 3:
                        break
                    current_ua = next_ua

                return content_bytes[:size]

    print(f"WARNING: Fisierul {file_name_full} nu exista!")
    return None

def citire_sector(ua_index):
    """Citește conținutul unui sector specificat (Unitate de Alocare) și îl returnează ca bytes."""
    with open("HDD.bin", "rb") as hdd:
        hdd.seek(ua_index * UA)
        return hdd.read(UA)

def disk_map(start_ua=576, num_ua=64):
    """
    Afișează o hartă/grilă vizuală a sectoarelor de pe disc.
    start_ua = 576: sare peste sectoarele de SYSTEM și ROOT și începe direct cu zona de date.
    num_ua = 64: arată primele 64 de blocuri (unități de alocare) din zona de date.
    """
    # Dicționar pentru maparea UA (Unității de Alocare) -> Numele fișierului,
    # folosit pentru a ști ce fișier ocupă fiecare bloc de pe disc.
    ua_ownership = {}
    
    # Deschidem fișierul binar care simulează HDD-ul în modul de citire binară ("rb")
    with open("HDD.bin", "rb") as hdd:
        
        # Parcurgem tabela de directoare (Root Directory) pentru numărul maxim de fișiere
        for i in range(Max_Files):
            # Calculăm offset-ul (poziția în byteți) fiecărei intrări; presupunând că o intrare are 16 bytes
            offset = (Root_Start + i) * 16
            hdd.seek(offset)
            entry = hdd.read(16) # Citim cei 16 bytes ai intrării curente
            
            # Verificăm dacă intrarea este validă/folosită (primul byte este diferit de 0)
            if entry[0] != 0:
                # Extragem și decodăm numele fișierului (primii 8 bytes), 
                # eliminând caracterele nule ("\x00") și spațiile inutile
                name = entry[0:8].rstrip(b"\x00").rstrip(b" ").decode("ascii")
                
                # Extragem prima Unitate de Alocare (UA) a fișierului din bytes-urile 13 și 14.
                # '<H' indică formatul Little-Endian, unsigned short (2 bytes).
                first_ua = struct.unpack("<H", entry[13:15])[0]
                
                current_ua = first_ua
                
                # Parcurgem lanțul de unități de alocare (FAT) pentru acest fișier
                while current_ua >= 576:
                    # Asociem UA curentă cu numele fișierului găsit
                    ua_ownership[current_ua] = name
                    
                    # Căutăm următoarea UA în tabela FAT (fiecare intrare are 2 bytes, deci index * 2)
                    hdd.seek(current_ua * 2)
                    next_ua = struct.unpack("<H", hdd.read(2))[0]
                    
                    # Verificăm dacă am ajuns la sfârșitul fișierului (End Of File, marcat prin valoarea 3)
                    if next_ua == 3:  # EOF
                        break
                        
                    # Trecem la următoarea UA din lanț
                    current_ua = next_ua

    # Afișăm antetul hărții discului
    print(f"\n--- HARTA DISC (Sectoare de Date de la {start_ua} la {start_ua + num_ua - 1}) ---")
    row_str = ""
    
    # Parcurgem numărul de blocuri cerut pentru afișare
    for i in range(num_ua):
        ua = start_ua + i
        
        # Verificăm dacă blocul curent aparține unui fișier (găsit în pașii anteriori)
        if ua in ua_ownership:
            # Formatăm numele la exact 4 caractere și îl centrăm 
            # pentru a menține coloanele grilei aliniate perfect
            label = ua_ownership[ua][:4].center(4)
            row_str += f"[{label}] "
        else:
            # Dacă blocul nu aparține unui fișier, verificăm direct tabela FAT pentru a-i afla starea
            with open("HDD.bin", "rb") as hdd:
                hdd.seek(ua * 2)
                fat_val = struct.unpack("<H", hdd.read(2))[0]
            
            # Interpretăm valoarea din FAT pentru a determina starea sectorului
            if fat_val == 0:
                row_str += "[ -- ] "   # Spațiu liber (nealocat)
            elif fat_val == 4:
                row_str += "[BAD ] "   # Sector defect (Bad sector)
            else:
                row_str += "[ ERR] "   # Sector orfan/Corupt (apare ca alocat în FAT, dar nu are niciun fișier asociat)
                
        # Trecem pe un rând nou după fiecare 8 blocuri (creăm o grilă cu 8 coloane)
        if (i + 1) % 8 == 0:
            print(row_str)
            row_str = ""
            
    # Tipărim rândul rămas în caz că numărul total de blocuri (num_ua) nu este multiplu de 8
    if row_str:
        print(row_str)
        
    # Printăm o linie de delimitare la final
    print("-" * 60 + "\n")

def inspect_system():
    """Funcție de inspecție pentru FAT și ROOT."""
    with open("HDD.bin", "rb") as hdd:
        print("\n=== INSPECTIE FAT (Primele 10 intrari de date) ===")
        # Citim de la începutul zonei de date (UA 576)
        # Fiecare intrare FAT are 2 byți
        hdd.seek(576 * 2) 
        for i in range(576, 586):
            val = struct.unpack("<H", hdd.read(2))[0]
            if val == 0:
                print(f"UA {i}: [ 0 ] (Liber)")
            elif val == 3:
                print(f"UA {i}: [ 3 ] (EOF - End of File)")
            elif val == 4:
                print(f"UA {i}: [ 4 ] (Defect)")
            else:
                print(f"UA {i}: Points to -> {val}")

        print("\n=== INSPECTIE ROOT (Sloturi Ocupate) ===")
        for i in range(Max_Files):
            offset = (Root_Start + i) * 16
            hdd.seek(offset)
            entry = hdd.read(16)
            
            # Verificăm dacă slotul nu este gol
            if entry[0] != 0:
                # Despachetăm fix cum ai împachetat în scriere_root
                name, ext, size, first_ua, extra = struct.unpack("<8s3sHHB", entry)
                
                # Curățăm caracterele goale
                clean_name = name.rstrip(b"\x00").rstrip(b" ").decode("ascii")
                clean_ext = ext.rstrip(b"\x00").rstrip(b" ").decode("ascii")
                
                print(f"Slot {i:02d} | RAW BINARY: {entry.hex()}")
                print(f"        | DECODED: Nume: '{clean_name}.{clean_ext}' | Size: {size}b | First UA: {first_ua}")
    print("==================================================\n")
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
            if len(content) < 3:
                print("Sintaxa invalida. Foloseste: create <nume> <marime> [optiuni]")
                continue
            nume_fisier = content[1]
            marime_fisier = int(content[2])
            if len(content) == 4 and content[3] in ["-ALFA", "-NUM", "-HEXA"]:
                if content[3] == "-ALFA":
                    creeare_fisier_alfa(nume_fisier, marime_fisier)
                elif content[3] == "-NUM":
                    creeare_fisier_num(nume_fisier, marime_fisier)
                elif content[3] == "-HEXA":
                    creeare_fisier_hexa(nume_fisier, marime_fisier)
            elif len(content) >= 4 and content[3] == "-text":
                text_string = " ".join(content[4:])
                if creare_fisier(nume_fisier, text_string.encode("ascii"), marime_fisier):
                    print(f"Fisierul {nume_fisier} a fost creat.")
            elif len(content) == 3:
                if creare_fisier(nume_fisier, b"", marime_fisier):
                    print(f"Fisierul gol {nume_fisier} ({marime_fisier} bytes) a fost alocat.")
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
            if len(content) == 2:
                copy_file(content[1])
            else:
                print("Sintaxa invalida. Foloseste: copy <source_name>")
        elif content[0] == "badsector":
            marcheaza_ua_defect(int(content[1]))
        elif content[0] == "read":
            data = citire_fisier(content[1])
            if data is not None:
                # Folosim errors='replace' pentru a nu crăpa dacă dăm de byți ciudați
                print(f"Continutul fisierului {content[1]}: {data.decode('ascii', errors='replace')}")
        elif content[0] == "readsector":
            data = citire_sector(int(content[1]))
            if data is not None:
                # Transformăm octetii într-un șir hexazecimal (ex: 61 62 63 00 00)
                hex_data = " ".join([f"{b:02X}" for b in data])
                
                # Creăm o reprezentare ASCII sigură (înlocuim byții neprintabili cu '.')
                ascii_data = "".join([chr(b) if 32 <= b <= 126 else "." for b in data])
                
                print(f"--- SECTOR {content[1]} ---")
                print(f"HEX   : {hex_data}")
                print(f"ASCII : {ascii_data}")
        elif content[0] == "map":
            disk_map()
        elif content[0] == "clear":
            
            print("\033[H\033[J", end="")
        elif content[0] == "help":
            print("Available commands:"
            "\n- create <file_name> <size> [-ALFA/-NUM/-HEXA/-text <continut>]"
            "\n- delete <file_name>"
            "\n- dir [-a]"
            "\n- rename <initial_name> <replace_name>"
            "\n- copy <source_name>"
            "\n- badsector <ua_index>"
            "\n- read <file_name>"
            "\n- readsector <ua_index>"
            "\n- map"
            "\n- clear"
            "\n- help"
            "\n- exit")
        elif content[0] == "inspect": inspect_system()     
        elif content[0] == "exit":
            print("Exiting...")
            break
        else:
            print("Unknown command. Please enter 'create', 'delete', dir , rename , copy , badsector or 'exit'.")

# Punctul de intrare în program
if __name__ == "__main__":
    bucla_principla()