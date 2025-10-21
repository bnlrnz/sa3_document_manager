{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
  buildInputs = with pkgs; [
    (python313.withPackages (ps: with ps; [
      flask
      flask-cors
      gunicorn
      pandas
      openpyxl
      requests
      tkinter
      # FastMCP - might need to install via pip if not in nixpkgs
    ]))
    # Install fastmcp via pip
    pkgs.python313Packages.pip
  ];
  
  shellHook = ''
    pip install fastmcp --quiet
    export API_BASE_URL="http://sa3.b3lo.de"
    echo "SA3 MCP Server environment ready"
  '';
}