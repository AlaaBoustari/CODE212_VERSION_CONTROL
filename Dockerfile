FROM eclipse-temurin:17-jre
WORKDIR /app
COPY target/reservations-1.0.0.jar app.jar
COPY target/lib/ lib/
ENV CODE212_HTTP_HOST=0.0.0.0
EXPOSE 8080
ENTRYPOINT ["java", "-cp", "app.jar:lib/*", "ma.uca.code212.Application"]
