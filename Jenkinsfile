pipeline {
    agent any

    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
    }

    environment {
        // Chantier 6 : JVM de courte durée. Compilation C1 seule, mêmes tests et même SBOM.
        JAVA_TOOL_OPTIONS = '-XX:TieredStopAtLevel=1 -XX:+UseSerialGC'
    }

    parameters {
        string(name: 'REVISION', defaultValue: '', description: 'SHA Git complet. Vide : révision SCM du job.')
        string(name: 'PROJET', defaultValue: '', description: 'Nom de la soumission. Vide : CI sans écriture en base.')
        string(name: 'VERSION', defaultValue: '', description: 'Identifiant de révision (V1, V2...). Vide : SHA.')
        string(name: 'IMAGE_OCI', defaultValue: '', description: 'Dépôt OCI du labo, sans tag.')
        string(name: 'IMAGE_CANDIDATE', defaultValue: '', description: 'Référence OCI à vérifier. Vide : image publiée par ce build.')
        booleanParam(name: 'MIGRATION_INVALIDE', defaultValue: false, description: 'Démonstration Flyway rouge.')
        booleanParam(name: 'PACT_SANS_COMMIT', defaultValue: false, description: 'Démonstration Pact rouge.')
        booleanParam(name: 'PREPARER_RECETTE', defaultValue: false, description: 'Préparer une proposition GitOps après vérification de provenance.')
    }

    stages {
        stage('Commit') {
            steps {
                checkout scm
                script {
                    if (params.REVISION) {
                        if (!(params.REVISION ==~ /[0-9a-f]{40}/)) {
                            error('REVISION doit contenir le SHA Git complet.')
                        }
                        sh 'git checkout --detach "$REVISION"'
                    }
                    env.SHA_SOURCE = sh(script: 'git rev-parse HEAD', returnStdout: true).trim()
                    if (params.REVISION && env.SHA_SOURCE != params.REVISION) {
                        error('La révision construite diffère du SHA demandé.')
                    }
                    echo "Commit ${env.SHA_SOURCE}, build ${env.BUILD_NUMBER}"
                }
            }
        }

        stage('Vérifications Maven') {
            steps {
                script {
                    env.DEBUT_BUILD = sh(script: 'date +%Y-%m-%dT%H:%M:%S%:z', returnStdout: true).trim()
                    int code = sh(script: '''
                        mvn -B clean verify \
                            -Ddemo.migration.invalide="$MIGRATION_INVALIDE" \
                            -Ddemo.pact.sansCommit="$PACT_SANS_COMMIT"
                    ''', returnStatus: true)
                    sh 'mkdir -p target'
                    writeFile file: 'target/resultat-build.json',
                        text: """{"commit":"${env.SHA_SOURCE}","buildNumber":${env.BUILD_NUMBER},"passed":${code == 0}}\n"""
                    // Chantier 6 : mêmes colonnes que ci/livraison.py. La recette ajoute DEPLOIEMENT et READY.
                    withEnv(["RESULTAT=${code == 0 ? 'BUILD_OK' : 'BUILD_KO'}"]) {
                        sh '''
                            set -eu
                            cle="${PROJET:-reservations},${VERSION:-$SHA_SOURCE},$SHA_SOURCE"
                            {
                                echo "projet,revision,commit_sha,evenement,horodatage,build,digest"
                                echo "$cle,COMMIT,$(git show -s --format=%cI HEAD),,"
                                echo "$cle,BUILD_DEBUT,$DEBUT_BUILD,$BUILD_NUMBER,"
                                echo "$cle,$RESULTAT,$(date +%Y-%m-%dT%H:%M:%S%:z),$BUILD_NUMBER,"
                            } > target/evenements.csv
                        '''
                    }
                    if (params.PROJET && !params.MIGRATION_INVALIDE && !params.PACT_SANS_COMMIT) {
                        if (code != 0) {
                            sh 'mvn -B -Dmaven.test.skip=true package'
                        }
                        sh '''
                            ci/projets soumettre "$PROJET" "$SHA_SOURCE"
                            ci/projets resultat "$PROJET" "$SHA_SOURCE" target/resultat-build.json
                        '''
                    }
                    if (code != 0) {
                        error('Maven a échoué. Publication et promotion bloquées.')
                    }
                }
            }
            post {
                always {
                    junit testResults: 'target/surefire-reports/TEST-*.xml', allowEmptyResults: true
                    archiveArtifacts artifacts: 'target/pacts/*.json,target/resultat-build.json,target/bom.json,target/evenements.csv',
                        allowEmptyArchive: true
                }
            }
        }

        stage('Publier l’image') {
            when { expression { params.IMAGE_OCI?.trim() } }
            steps {
                sh '''
                    set -eu
                    tag="$SHA_SOURCE-$(date +%s)-$BUILD_NUMBER"
                    docker buildx build --push \
                        --label "org.opencontainers.image.revision=$SHA_SOURCE" \
                        --tag "$IMAGE_OCI:$tag" --metadata-file target/image-metadata.json .
                    ci/projets provenance "$SHA_SOURCE" "$BUILD_NUMBER" "$IMAGE_OCI" \
                        target/image-metadata.json target/provenance.json > target/image-reference.txt
                    cat target/provenance.json target/image-reference.txt
                '''
            }
            post {
                always {
                    archiveArtifacts artifacts: 'target/provenance.json,target/image-reference.txt',
                        allowEmptyArchive: true, fingerprint: true
                }
            }
        }

        stage('Vérifier avant promotion') {
            when { expression { params.IMAGE_OCI?.trim() } }
            steps {
                sh '''
                    set -eu
                    reference=$(cat target/image-reference.txt)
                    ci/projets verifier target/provenance.json "$SHA_SOURCE" "$BUILD_NUMBER" \
                        "${IMAGE_CANDIDATE:-$reference}"
                    docker pull "$reference"
                    if [ -n "$PROJET" ]; then
                        ci/projets digest "$PROJET" "$SHA_SOURCE" "$BUILD_NUMBER" "${reference##*@}"
                    fi
                '''
            }
        }

        stage('Préparer la recette GitOps') {
            when { expression { params.PREPARER_RECETTE } }
            steps {
                sh '''
                    set -eu
                    test -n "$IMAGE_OCI"
                    reference=$(cat target/image-reference.txt)
                    ci/projets preparer-recette target/resultat-build.json target/provenance.json \
                        "$SHA_SOURCE" "$BUILD_NUMBER" "$reference" target/reservations-recette.yaml
                    # Le dépôt Git de configuration ne change qu'après revue de cette proposition.
                    cat target/reservations-recette.yaml
                '''
                archiveArtifacts artifacts: 'target/reservations-recette.yaml', fingerprint: true
            }
        }
    }
}
