# PyramidOS - Virtual File System

PyramidOS este un emulator simplificat al unui sistem de operare / sistem de fișiere, scris în Python. Acesta simulează funcționarea unui hard disk la nivel binar folosind arhitectura clasică de tip **FAT** (File Allocation Table).

Tot "discul" este un singur fișier fizic real numit `HDD.bin`, pe care scriptul îl partiționează, mapează și pe care execută operații de scriere/citire la nivel de byte.

## 💾 Structura Discului (Arhitectura)

Discul virtual are o dimensiune fixă de **64KB** și este fragmentat în **4096 Unități de Alocare (UA)**, unde fiecare UA are mărimea de **16 byți**.

Spațiul discului este împărțit în trei mari zone:
1. **Zona FAT (File Allocation Table):** Gestionează starea fiecărui sector de pe disc (0 = Liber, 3 = Sfârșit fișier, etc.). Se află la începutul discului.
2. **Zona ROOT (Directorul Rădăcină):** Începe de la UA 512. Aici se stochează metadatele (nume, extensie, mărime, locație start) a maxim 64 de fișiere diferite.
3. **Zona de Date:** Începe de la UA 576. Aici sunt efectiv scrise "bucățile" fișierelor utilizatorului.

## 🛠️ Cum să rulezi

1. Asigură-te că ai Python 3 instalat.
2. Execută în terminal comanda:
   ```bash
   python OS.py