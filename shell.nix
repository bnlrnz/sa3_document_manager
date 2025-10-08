{ pkgs ? import <nixpkgs> {} }:
pkgs.mkShell {
  buildInputs = [
    pkgs.python313
    pkgs.python313Packages.pandas
    pkgs.python313Packages.openpyxl
    pkgs.python313Packages.pathlib2
    pkgs.python313Packages.requests
    pkgs.python313Packages.tkinter
    pkgs.python313Packages.ipdb
  ];
  shellHook = ''
  '';
}
