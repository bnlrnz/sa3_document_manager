{
  description = "3GPP SA3 Document Manager Flask API and web UI";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f system nixpkgs.legacyPackages.${system});
    in
    {
      packages = forAllSystems (
        system: pkgs:
        let
          runtimePython = pkgs.python313.withPackages (ps: with ps; [
            flask
            flask-cors
            gunicorn
            pandas
            openpyxl
            requests
          ]);

          app = pkgs.stdenv.mkDerivation {
            pname = "sa3-document-manager";
            version = "0.1.0";
            src = self;

            nativeBuildInputs = [ pkgs.makeWrapper ];
            dontConfigure = true;
            dontBuild = true;

            installPhase = ''
              runHook preInstall

              mkdir -p $out/share/sa3-document-manager
              cp \
                sa3_document_manager.py \
                sa3_document_manager_api.py \
                wsgi.py \
                $out/share/sa3-document-manager/
              cp -r static $out/share/sa3-document-manager/

              makeWrapper ${runtimePython}/bin/gunicorn $out/bin/sa3-document-manager \
                --add-flags "--pythonpath $out/share/sa3-document-manager"

              runHook postInstall
            '';

            meta = with pkgs.lib; {
              description = "3GPP SA3 meeting document manager REST API and web UI";
              homepage = "https://github.com/bnlrnz/sa3_document_manager";
              mainProgram = "sa3-document-manager";
              platforms = systems;
            };
          };
        in
        {
          default = app;
          inherit app;
        }
      );

      apps = forAllSystems (system: _: {
        default = {
          type = "app";
          program = "${self.packages.${system}.default}/bin/sa3-document-manager";
          meta.description = "Run the SA3 Document Manager with gunicorn";
        };
      });

      devShells = forAllSystems (
        system: pkgs:
        let
          python = pkgs.python313.withPackages (ps: with ps; [
            flask
            flask-cors
            gunicorn
            pandas
            openpyxl
            requests
          ]);
        in
        {
          default = pkgs.mkShell {
            packages = [ python ];
            shellHook = ''
              export API_BASE_URL="http://sa3.b3lo.de"
              echo "SA3 Document Manager development shell"
              echo "  Python: $(python --version 2>&1)"
              echo "  Run:    python sa3_document_manager_api.py"
              echo "  Serve:  gunicorn --bind 127.0.0.1:5000 wsgi:app"
            '';
          };
        }
      );

      checks = forAllSystems (system: _: {
        default = self.packages.${system}.default;
      });

      formatter = forAllSystems (system: pkgs: pkgs.nixfmt);
    };
}
