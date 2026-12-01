pipeline {
    agent any
    options {
        timestamps()
        disableConcurrentBuilds()
    }
    environment {
        AWS_REGION = 'ap-south-1'
        AWS_ACCOUNT_ID = '658469473117'
        ECR_REPO = 'villa'
        EKS_CLUSTER = 'complaintbox-eks'
        IMAGE_URI = '658469473117.dkr.ecr.ap-south-1.amazonaws.com/villa'
        NAMESPACE = 'villa'
    }
    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }
        stage('Semgrep SAST') {
            steps {
                sh '''
                    docker run --rm \
                      -v "$WORKSPACE:/src" \
                      semgrep/semgrep \
                      semgrep scan --config auto --json \
                      --output /src/semgrep-report.json /src || true
                '''
            }
        }
        stage('Trivy Filesystem Scan') {
            steps {
                sh '''
                    docker run --rm \
                      -v "$WORKSPACE:/src" \
                      aquasec/trivy:latest \
                      fs --format json \
                      --output /src/trivy-fs-report.json /src || true
                '''
            }
        }
        stage('Docker Build') {
            steps {
                sh '''
                    docker build -t $IMAGE_URI:build-$BUILD_NUMBER .
                '''
            }
        }
        stage('Trivy Image Scan') {
            steps {
                sh '''
                    docker run --rm \
                      -v /var/run/docker.sock:/var/run/docker.sock \
                      -v "$WORKSPACE:/src" \
                      -v /root/.cache:/root/.cache \
                      aquasec/trivy:latest \
                      image --format json \
                      --output /src/trivy-image-report.json \
                      $IMAGE_URI:build-$BUILD_NUMBER || true
                '''
            }
        }
        stage('Push to ECR') {
            steps {
                sh '''
                    aws ecr describe-repositories \
                      --repository-names $ECR_REPO \
                      --region $AWS_REGION >/dev/null 2>&1 || \
                    aws ecr create-repository \
                      --repository-name $ECR_REPO \
                      --region $AWS_REGION
                    aws ecr get-login-password --region $AWS_REGION |
                    docker login --username AWS --password-stdin \
                      $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com
                    docker tag $IMAGE_URI:build-$BUILD_NUMBER $IMAGE_URI:latest
                    docker push $IMAGE_URI:build-$BUILD_NUMBER
                    docker push $IMAGE_URI:latest
                '''
            }
        }
        stage('GitOps Image Update') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'github-credentials',
                    usernameVariable: 'GIT_USER',
                    passwordVariable: 'GIT_TOKEN'
                )]) {
                    sh '''
                        set -eu
                        git config user.name "Jenkins"
                        git config user.email "jenkins@example.com"
                        python3 -c 'import os; from pathlib import Path; p=Path("k8s/deployment.yaml"); lines=p.read_text().splitlines(); matches=[i for i,line in enumerate(lines) if line.strip().startswith("image:")]; assert len(matches)==1, "Expected one image line"; i=matches[0]; indent=lines[i][:len(lines[i])-len(lines[i].lstrip())]; lines[i]=indent+"image: "+os.environ["IMAGE_URI"]+":build-"+os.environ["BUILD_NUMBER"]; p.write_text("\\n".join(lines)+"\\n")'
                        git add k8s/deployment.yaml
                        git commit -m "Deploy Villa build-$BUILD_NUMBER" || true
                        printf '%s\\n' '#!/bin/sh' 'case "$1" in' '  *Username*) echo "$GIT_USER" ;;' '  *Password*) echo "$GIT_TOKEN" ;;' 'esac' > /tmp/villa-askpass.sh
                        chmod +x /tmp/villa-askpass.sh
                        export GIT_ASKPASS=/tmp/villa-askpass.sh
                        export GIT_TERMINAL_PROMPT=0
                        git pull --rebase origin main
                        git push origin HEAD:main
                        rm -f /tmp/villa-askpass.sh
                    '''
                }
            }
        }

        stage('Configure EKS and Argo CD') {
            steps {
                sh '''
                    aws eks update-kubeconfig \
                      --region $AWS_REGION \
                      --name $EKS_CLUSTER
                    kubectl apply -f argocd/application.yaml
                '''
            }
        }
        stage('Verify Deployment') {
            steps {
                sh '''
                    echo "Waiting for Villa deployment..."
                    kubectl rollout status deployment/villa \
                      -n $NAMESPACE --timeout=300s
                    kubectl get pods -n $NAMESPACE
                    kubectl get svc -n $NAMESPACE
                '''
            }
        }
        stage('ZAP DAST Scan') {
    steps {
        sh '''
            set +e
            mkdir -p zap-reports

            kubectl port-forward -n villa svc/villa-service 8000:80 --address 127.0.0.1 > zap-port-forward.log 2>&1 &
            PF_PID=$!

            READY=0
            for i in $(seq 1 30); do
                if curl -fsS http://127.0.0.1:8000/ -o /dev/null; then
                    READY=1
                    break
                fi
                sleep 2
            done

            if [ "$READY" -ne 1 ]; then
                echo "Port-forward failed to become ready:"
                cat zap-port-forward.log
                kill $PF_PID 2>/dev/null
                exit 1
            fi

            docker run --rm --user root --network host \
                -v "$WORKSPACE/zap-reports:/zap/wrk/:rw" \
                ghcr.io/zaproxy/zaproxy:stable \
                zap-baseline.py \
                -t http://127.0.0.1:8000/ \
                -J zap-report.json \
                -r zap-report.html \
                -I || true

            kill $PF_PID 2>/dev/null
             '''
            }
        }
    }
    post {
        always {
            archiveArtifacts artifacts: 'semgrep-report.json,trivy-fs-report.json,trivy-image-report.json,zap-reports/*', allowEmptyArchive: true
            sh 'docker image prune -f || true'
        }
        failure {
            echo 'Villa DevSecOps pipeline failed. Check the failed stage.'
        }
        success {
            echo 'Villa DevSecOps pipeline completed successfully.'
        }
    }
}

