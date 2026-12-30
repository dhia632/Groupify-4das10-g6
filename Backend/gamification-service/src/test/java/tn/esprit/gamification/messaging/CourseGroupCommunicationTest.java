package tn.esprit.gamification.messaging;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import tn.esprit.gamification.client.GroupDTO;
import tn.esprit.gamification.messaging.event.GroupesPubliesMessage;
import tn.esprit.gamification.messaging.event.InboundPayloads.GroupsPublished;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** Vérifie que les formats du Course / Group Service sont bien lus par la gamification. */
class CourseGroupCommunicationTest {

    private final ObjectMapper json = new ObjectMapper();

    /** Asynchrone : message RabbitMQ de l'exchange "groupes.publies". */
    @Test
    void litLeMessageDesGroupesPublies() throws Exception {
        String message = """
                {"demandeId":1,"projetId":5,"classeId":3,
                 "groupes":[{"groupeId":11,"nom":"Les Champions","etudiantIds":[101,102]}]}
                """;

        GroupesPubliesMessage recu = json.readValue(message, GroupesPubliesMessage.class);
        GroupsPublished resultat = CourseGroupConsumer.toPayload(7L, recu);

        assertEquals(7L, resultat.courseId());
        assertEquals("Les Champions", resultat.groups().get(0).name());
        assertEquals(List.of("101", "102"), resultat.groups().get(0).memberIds());
    }

    /** Synchrone : réponse OpenFeign de GET /api/groups/{id}. */
    @Test
    void trouveLeModuleDansLaReponseDuGroupe() throws Exception {
        String reponse = """
                {"id":11,"nom":"Les Champions","statut":"PROPOSE",
                 "version":{"id":4,"publiee":true,
                  "demande":{"id":1,"projet":{"id":5,"titre":"Projet","module":{"id":7,"code":"AWD"}}}}}
                """;

        GroupDTO groupe = json.readValue(reponse, GroupDTO.class);

        assertEquals(7L, groupe.moduleId());
        assertTrue(groupe.estPublie());
    }
}
