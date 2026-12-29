pipeline {
    agent any

    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
    }

    parameters {
        string(name: 'REVISION', defaultValue: '', description: 'SHA Git complet. Vide : révision SCM du job.')
        string(name: 'PROJET', defaultValue: '', description: 'Nom de la soumission. Vide : CI sans écriture en base.')
        booleanParam(name: 'MIGRATION_INVALIDE', defaultValue: false, description: 'Démonstration Flyway rouge.')
        booleanParam(name: 'PACT_SANS_COMMIT', defaultValue: false, description: 'Démonstration Pact rouge.')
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
                    int code = sh(script: '''
                        mvn -B clean verify \
                            -Ddemo.migration.invalide="$MIGRATION_INVALIDE" \
                            -Ddemo.pact.sansCommit="$PACT_SANS_COMMIT"
                    ''', returnStatus: true)
                    sh 'mkdir -p target'
                    writeFile file: 'target/resultat-build.json',
                        text: """{"commit":"${env.SHA_SOURCE}","buildNumber":${env.BUILD_NUMBER},"passed":${code == 0}}\n"""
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
                        error('Maven a échoué. Contrôles bloqués.')
                    }
                }
            }
            post {
                always {
                    junit testResults: 'target/surefire-reports/TEST-*.xml', allowEmptyResults: true
                    archiveArtifacts artifacts: 'target/pacts/*.json,target/resultat-build.json',
                        allowEmptyArchive: true
                }
            }
        }

    }
}
