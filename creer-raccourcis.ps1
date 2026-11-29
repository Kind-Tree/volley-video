# Cree les raccourcis de la fenetre de telechargement : Bureau et menu Demarrer.
# Fichier volontairement sans accents (PowerShell 5.1) : [char]0xE9 = e accent aigu.
$ErrorActionPreference = 'Stop'
$identite = 'VBG.Telechargeur'   # meme valeur que dans telecharger.pyw
$e = [char]0xE9
$nom = "T${e}l${e}charger une vid${e}o.lnk"

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class IdentiteRaccourci {
  [StructLayout(LayoutKind.Sequential, Pack = 4)]
  public struct Cle { public Guid format; public uint numero; }
  [StructLayout(LayoutKind.Explicit)]
  public struct Valeur {
    [FieldOffset(0)] public ushort type;
    [FieldOffset(8)] public IntPtr texte;
    [FieldOffset(16)] public IntPtr reste;
  }
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IPropertyStore {
    void GetCount(out uint nombre);
    void GetAt(uint rang, out Cle cle);
    void GetValue(ref Cle cle, out Valeur valeur);
    void SetValue(ref Cle cle, ref Valeur valeur);
    void Commit();
  }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHGetPropertyStoreFromParsingName(string chemin, IntPtr contexte, int mode,
    ref Guid iid, out IPropertyStore magasin);
  public static void Ecrire(string chemin, string identite) {
    Guid iid = typeof(IPropertyStore).GUID;
    IPropertyStore magasin;
    SHGetPropertyStoreFromParsingName(chemin, IntPtr.Zero, 2, ref iid, out magasin);
    Cle cle = new Cle();
    cle.format = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
    cle.numero = 5;
    Valeur valeur = new Valeur();
    valeur.type = 31;
    valeur.texte = Marshal.StringToCoTaskMemUni(identite);
    magasin.SetValue(ref cle, ref valeur);
    magasin.Commit();
    Marshal.FreeCoTaskMem(valeur.texte);
    Marshal.ReleaseComObject(magasin);
  }
}
'@

$shell = New-Object -ComObject WScript.Shell
foreach ($dossier in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) {
  $chemin = Join-Path $dossier $nom
  $raccourci = $shell.CreateShortcut($chemin)
  $raccourci.TargetPath = (Get-Command pyw).Source
  $raccourci.Arguments = "-3 `"$PSScriptRoot\telecharger.pyw`""
  $raccourci.WorkingDirectory = $PSScriptRoot
  $raccourci.IconLocation = "$PSScriptRoot\charte\logo-vbg.ico,0"
  $raccourci.Save()
  [IdentiteRaccourci]::Ecrire($chemin, $identite)
  "Raccourci : $chemin"
}
& "$env:SystemRoot\System32\ie4uinit.exe" -show   # rafraichit les icones affichees
