package tn.esprit.gamification.messaging;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.stereotype.Component;
import tn.esprit.gamification.client.GroupClient;
import tn.esprit.gamification.client.ProjectDTO;
import tn.esprit.gamification.messaging.event.GroupesPubliesMessage;
import tn.esprit.gamification.messaging.event.InboundPayloads.GroupsPublished;
import tn.esprit.gamification.messaging.event.InboundPayloads.PublishedGroup;
import tn.esprit.gamification.messaging.event.PlatformEvent;
import tn.esprit.gamification.service.EventProcessingService;

import java.time.Instant;
import java.util.List;

/**
 * Reçoit les groupes validés dans le Course / Group Service et crée les équipes.
 * Ce message est au format du Course / Group Service : on le traduit ici, puis le traitement habituel s'applique.
 */
@Component
public class CourseGroupConsumer {

    private static final Logger log = LoggerFactory.getLogger(CourseGroupConsumer.class);

    private final GroupClient groupClient;
    private final EventProcessingService processingService;

    public CourseGroupConsumer(GroupClient groupClient, EventProcessingService processingService) {
        this.groupClient = groupClient;
        this.processingService = processingService;
    }

    @RabbitListener(queues = "${gamification.rabbit.groups-queue}")
    public void onGroupesPublies(GroupesPubliesMessage message) {
        if (message.demandeId() == null || message.projetId() == null || message.groupes() == null) {
            throw new IllegalArgumentException("Message groupes.publies incomplet : " + message);
        }
        log.info("Groupes publiés reçus : demande {}, {} groupe(s)", message.demandeId(), message.groupes().size());

        // Le message ne contient pas le module : appel SYNCHRONE (OpenFeign) pour le connaître.
        // Si le service est arrêté, l'exception déclenche les nouvelles tentatives puis la DLQ.
        ProjectDTO project = groupClient.getProject(message.projetId());
        if (project == null || project.moduleId() == null) {
            throw new IllegalStateException("Module introuvable pour le projet " + message.projetId());
        }

        // Une demande n'est publiée qu'une fois : son numéro sert d'identifiant contre les doublons
        processingService.handle(RabbitConfig.GROUPS_PUBLISHED, new PlatformEvent(
                "groupes-publies:" + message.demandeId(),
                RabbitConfig.GROUPS_PUBLISHED,
                Instant.now(),
                toPayload(project.moduleId(), message)));
    }

    static GroupsPublished toPayload(Long moduleId, GroupesPubliesMessage message) {
        List<PublishedGroup> groups = message.groupes().stream()
                .map(g -> new PublishedGroup(g.groupeId(), g.nom(),
                        g.etudiantIds() == null ? List.of() : g.etudiantIds().stream().map(String::valueOf).toList(),
                        0))
                .toList();
        return new GroupsPublished(moduleId, groups);
    }
}
