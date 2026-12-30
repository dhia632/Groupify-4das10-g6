package tn.esprit.profiling.producer;

import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.stereotype.Service;

@Service
public class ProfileProducer {

    private final RabbitTemplate rabbitTemplate;

    public ProfileProducer(RabbitTemplate rabbitTemplate) {
        this.rabbitTemplate = rabbitTemplate;
    }

    public void envoyerNotification(String message) {
        rabbitTemplate.convertAndSend("profileQueue", message);
        System.out.println("Notification envoyée à RabbitMQ : " + message);
    }
}