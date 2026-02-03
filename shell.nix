let
  unstableTarball =
    fetchTarball
      https://github.com/NixOS/nixpkgs/archive/nixos-unstable.tar.gz;
  pkgs = import <nixpkgs> {}; 
  unstable = import unstableTarball {};

  shell = pkgs.mkShell {
    buildInputs = with pkgs; [
      #unstable.python314Packages.fastmcp
      (python313.withPackages (ps: with ps; [
        fastmcp
        flask
        flask-cors
        gunicorn
        pandas
        openpyxl
        requests
        tkinter
      ]))
    ];
    
    shellHook = ''
      export API_BASE_URL="http://sa3.b3lo.de"
      echo "SA3 MCP Server environment ready"
    '';
  };
in shell
